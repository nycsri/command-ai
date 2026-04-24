import asyncio
import json
import os
import threading
from datetime import datetime
from agents.vision_agent import VisionAgent
from aiokafka import AIOKafkaConsumer
from agents.text_agent import TextAgent
from agents.audio_agent import AudioAgent
from agents.video_agent import VideoAgent
from agents.kafka_mixin import KafkaMixin
from agents.query_planner import QueryPlanner
from agents.response_ranker import ResponseRanker
from kafka_config import BROKER, Topics, OUTPUT_TYPES
from database import db
from event_bus import event_bus

REQUEST_TIMEOUT_SECONDS = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "600"))


# ── Async Task Manager ────────────────────────────────────────────────────────

class AsyncOrchestrator:
    def __init__(self, mode="local"):
        self.mode = mode
        self.running_tasks = {}
        self.task_counter = 0

    async def process_request_async(
        self, output_type: str, topic: str, prompt: str,
        task_id: int, request_db_id: int,
        conversation_history: list | None = None,
    ):
        """Process a request: plan → dispatch agents → rank → emit SSE events throughout."""
        history = conversation_history or []
        try:
            await db.update_request_status(request_db_id, 'processing')
            await event_bus.emit(request_db_id, {"type": "status", "status": "processing"})

            async def _run_pipeline():
                # Always plan — for "auto" the planner picks modalities;
                # for explicit types it still enhances the prompt for that modality.
                print(f"\n[Task {task_id}] Planning ({output_type}): {prompt[:60]}…")
                await event_bus.emit(request_db_id, {"type": "status", "status": "planning"})
                plan = await QueryPlanner().plan(prompt, history,
                                                 forced_type=None if output_type == "auto" else output_type)
                if output_type == "auto":
                    output_types = plan["output_types"]
                else:
                    output_types = [output_type]
                enhanced_prompt = plan["enhanced_prompt"]
                reasoning = plan["reasoning"]
                print(f"\n[Task {task_id}] Plan → {output_types}  '{reasoning}'")
                await db.update_request_plan(request_db_id, output_types, enhanced_prompt, reasoning)
                await event_bus.emit(request_db_id, {
                    "type": "plan",
                    "planned_output_types": output_types,
                    "reasoning": reasoning,
                    "enhanced_prompt": enhanced_prompt,
                })

                if self.mode == "local":
                    await self._run_local_async(output_types, topic, enhanced_prompt, task_id, request_db_id, history)
                else:
                    await self._run_kafka_async(output_types[0], topic, enhanced_prompt, task_id, request_db_id)
                await self._rank_responses(request_db_id, enhanced_prompt, task_id)

            await asyncio.wait_for(_run_pipeline(), timeout=REQUEST_TIMEOUT_SECONDS)
            await db.update_request_status(request_db_id, 'completed')
            await event_bus.emit(request_db_id, {"type": "done", "status": "completed"})

        except asyncio.TimeoutError:
            error_msg = f"Request timed out after {REQUEST_TIMEOUT_SECONDS} seconds"
            print(f"\n[Task {task_id}] Error: {error_msg}")
            await db.update_request_status(request_db_id, 'failed', error_msg)
            await event_bus.emit(request_db_id, {"type": "done", "status": "failed", "error": error_msg})
        except Exception as e:
            error_msg = str(e)
            print(f"\n[Task {task_id}] Error: {error_msg}")
            await db.update_request_status(request_db_id, 'failed', error_msg)
            await event_bus.emit(request_db_id, {"type": "done", "status": "failed", "error": error_msg})
        finally:
            if task_id in self.running_tasks:
                del self.running_tasks[task_id]
            print(f"\n[Task {task_id}] Completed.")

    async def _rank_responses(self, request_db_id: int, query: str, task_id: int):
        """Run the LLM ranker, persist rankings, then emit a responses_ranked event."""
        try:
            details = await db.get_request_details(request_db_id)
            responses = details.get("responses", []) if details else []
            if not responses:
                return
            ranked = await ResponseRanker().rank(query, responses)
            for position, item in enumerate(ranked, 1):
                resp = responses[item["index"]]
                await db.save_response_ranking(
                    int(resp["id"]), position, item["score"], item["reasoning"]
                )
            print(f"\n[Task {task_id}] Rankings stored for {len(ranked)} response(s)")
            # Emit updated responses with rank info
            updated = await db.get_request_details(request_db_id)
            if updated:
                await event_bus.emit(request_db_id, {
                    "type": "responses_ranked",
                    "responses": updated.get("responses", []),
                })
        except Exception as e:
            print(f"\n[Task {task_id}] Warning: ranking failed ({e})")

    async def _run_local_async(self, output_types: list, topic: str, prompt: str,
                               task_id: int, request_db_id: int, history: list | None = None):
        """Fan out to all requested agents concurrently."""
        tasks = [
            self._dispatch_one(ot, topic, prompt, task_id, request_db_id, history or [])
            for ot in output_types
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for ot, result in zip(output_types, results):
            if isinstance(result, Exception):
                err = str(result)
                print(f"\n[Task {task_id}] Agent '{ot}' failed: {err}")
                response_id = await db.save_response(request_db_id, 'error', f"[{ot} agent error] {err}")
                await event_bus.emit(request_db_id, {"type": "response_added", "response": {
                    "id": str(response_id), "response_type": "error", "content": f"[{ot} agent error] {err}",
                    "created_at": datetime.now().isoformat(),
                }})

    async def _dispatch_one(self, output_type: str, topic: str, prompt: str,
                            task_id: int, request_db_id: int, history: list | None = None):
        """Run a single agent, persist its result, store blob, and emit response_added."""
        import os, time
        history = history or []

        if output_type == "text":
            response = await TextAgent().run(topic, prompt, conversation_history=history)
            print(f"\n[Task {task_id}][text] {response[:80]}…")
            response_id = await db.save_response(request_db_id, 'text', response)
            await event_bus.emit(request_db_id, {"type": "response_added", "response": {
                "id": str(response_id), "response_type": "text", "content": response,
                "created_at": datetime.now().isoformat(),
            }})

        elif output_type == "audio":
            os.makedirs("outputs", exist_ok=True)
            output_path = os.path.join("outputs", f"audio_{task_id}_{int(time.time())}.wav")
            audio_path = await AudioAgent().run(topic, prompt, output_path)
            print(f"\n[Task {task_id}][audio] saved: {audio_path}")
            response_id = await db.save_response(
                request_db_id, 'audio', audio_path, {'file_path': audio_path})
            await _store_blob(audio_path, response_id, 'audio/wav', task_id)
            await event_bus.emit(request_db_id, {"type": "response_added", "response": {
                "id": str(response_id), "response_type": "audio", "content": audio_path,
                "created_at": datetime.now().isoformat(),
            }})

        elif output_type == "video":
            os.makedirs("outputs", exist_ok=True)
            output_path = os.path.join("outputs", f"video_{task_id}_{int(time.time())}.mp4")
            video_path = await VideoAgent().run(topic, prompt, output_path)
            print(f"\n[Task {task_id}][video] saved: {video_path}")
            response_id = await db.save_response(
                request_db_id, 'video', video_path, {'file_path': video_path})
            await _store_blob(video_path, response_id, 'video/mp4', task_id)
            await event_bus.emit(request_db_id, {"type": "response_added", "response": {
                "id": str(response_id), "response_type": "video", "content": video_path,
                "created_at": datetime.now().isoformat(),
            }})

        elif output_type == "vision":
            import re as _re
            # Extract an attached image path from the prompt if present
            file_match = _re.search(r'\[attached file: (.+?)\]', prompt)
            if file_match and os.path.isfile(file_match.group(1)):
                image_path = file_match.group(1)
                vision_task = "describe"
                vision_output = await VisionAgent().run(vision_task, image_path)
                text_output = str(vision_output)
            else:
                # No image attached — use TextAgent to narrate what the scene would look like
                vision_prompt = f"Describe in vivid detail what the following would look like as an image: {prompt}"
                text_output = await TextAgent().run("vision", vision_prompt)

            print(f"\n[Task {task_id}][vision] {text_output[:80]}…")
            if os.path.isfile(text_output):
                mime = _image_mime(text_output)
                response_id = await db.save_response(
                    request_db_id, 'image', text_output, {'file_path': text_output})
                await _store_blob(text_output, response_id, mime, task_id)
                rtype = "image"
            else:
                response_id = await db.save_response(request_db_id, 'vision_output', text_output)
                rtype = "vision_output"
            await event_bus.emit(request_db_id, {"type": "response_added", "response": {
                "id": str(response_id), "response_type": rtype, "content": text_output,
                "created_at": datetime.now().isoformat(),
            }})

    async def _run_kafka_async(self, output_type: str, topic: str, prompt: str, task_id: int, request_db_id: int):
        """Run Kafka processing asynchronously."""
        mixin = KafkaMixin()
        request_topic = Topics.request_topic(output_type)
        request_id = await mixin.publish(request_topic, {"topic": topic, "prompt": prompt})
        print(f"\n[Task {task_id}] Published to {request_topic} [{request_id[:8]}]")

        # Update the request record with the Kafka request_id
        await self._update_request_kafka_id(request_db_id, request_id)

        consumer = AIOKafkaConsumer(
            Topics.PIPELINE_DONE,
            bootstrap_servers=BROKER,
            group_id=f"main-{request_id}",
            auto_offset_reset="earliest",
        )
        await consumer.start()
        try:
            async for msg in consumer:
                data = json.loads(msg.value)
                if data["request_id"] == request_id:
                    p = data["payload"]
                    if output_type == "text":
                        response = p.get('response', '')
                        print(f"\n[Task {task_id}] Response:\n{response}")
                        await db.save_response(request_db_id, 'text', response)
                    elif output_type == "audio":
                        audio_path = p.get('audio_path')
                        print(f"\n[Task {task_id}] Audio saved: {audio_path}")
                        await db.save_response(request_db_id, 'audio_path', audio_path or '', {'file_path': audio_path})
                    elif output_type == "video":
                        video_path = p.get('video_path')
                        print(f"\n[Task {task_id}] Video saved: {video_path}")
                        await db.save_response(request_db_id, 'video_path', video_path or '', {'file_path': video_path})
                    elif output_type == "vision":
                        vision_output = p.get('vision_output', '')
                        print(f"\n[Task {task_id}] Vision output: {vision_output}")
                        await db.save_response(request_db_id, 'vision_output', vision_output)
                    break
        finally:
            await consumer.stop()

    async def _update_request_kafka_id(self, request_db_id: int, kafka_request_id: str):
        """Update request record with Kafka request ID."""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._update_request_kafka_id_sync, request_db_id, kafka_request_id)

    def _update_request_kafka_id_sync(self, request_db_id: int, kafka_request_id: str):
        """Synchronous version."""
        db.redis_client.hset(f"request:{request_db_id}", "request_id", kafka_request_id)

    async def submit_request_async(self, output_type: str, topic: str, prompt: str) -> int:
        """Submit a new request for async processing."""
        self.task_counter += 1
        task_id = self.task_counter

        # Create database record first
        request_db_id = await db.create_request(task_id, None, output_type, topic, prompt, self.mode)

        # Create and store the task
        task = asyncio.create_task(
            self.process_request_async(output_type, topic, prompt, task_id, request_db_id)
        )
        self.running_tasks[task_id] = task

        print(f"\n[Task {task_id}] Submitted for processing (DB ID: {request_db_id}).")
        return task_id

    def submit_request(self, event_loop, output_type: str, topic: str, prompt: str) -> int:
        """Submit a new request from a non-async thread using the main event loop."""
        future = asyncio.run_coroutine_threadsafe(
            self.submit_request_async(output_type, topic, prompt),
            event_loop,
        )
        return future.result()

    def get_active_tasks(self):
        """Get list of currently active task IDs."""
        return list(self.running_tasks.keys())

    def cancel_task(self, task_id: int):
        """Cancel a specific task."""
        if task_id in self.running_tasks:
            self.running_tasks[task_id].cancel()
            del self.running_tasks[task_id]
            print(f"\n[Task {task_id}] Cancelled.")
            return True
        return False

    def cancel_all_tasks(self):
        """Cancel all active tasks."""
        for task_id in list(self.running_tasks.keys()):
            self.cancel_task(task_id)

    async def get_request_history(self, limit: int = 10):
        """Get recent request history."""
        return await db.get_request_history(limit)

    async def get_request_details(self, request_db_id: int):
        """Get details of a specific request."""
        return await db.get_request_details(request_db_id)

    async def get_stats(self):
        """Get database statistics."""
        return await db.get_stats()


async def _store_blob(file_path: str, response_id: int, mime_type: str, task_id: int):
    """Read a file and store its bytes as a blob in the database."""
    import asyncio
    try:
        loop = asyncio.get_running_loop()
        data = await loop.run_in_executor(None, _read_bytes, file_path)
        await db.save_blob(response_id, data, mime_type)
        print(f"\n[Task {task_id}] Blob stored: {len(data):,} bytes ({mime_type})")
    except Exception as e:
        print(f"\n[Task {task_id}] Warning: could not store blob for {file_path}: {e}")


def _read_bytes(path: str) -> bytes:
    with open(path, 'rb') as f:
        return f.read()


def _image_mime(path: str) -> str:
    ext = path.rsplit('.', 1)[-1].lower()
    return {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
            'gif': 'image/gif', 'webp': 'image/webp'}.get(ext, 'image/png')


# ── Interactive Prompt ────────────────────────────────────────────────────────

def input_thread(orchestrator, loop):
    """Run input loop in separate thread"""
    while True:
        try:
            # Get output type
            output_type = ""
            while output_type not in OUTPUT_TYPES:
                output_type = input(f"\nOutput type {OUTPUT_TYPES} (or 'status', 'cancel <id>', 'history', 'stats', 'details <id>', 'quit'): ").strip().lower()

                if output_type in {"quit", "exit"}:
                    print("\nShutting down...")
                    orchestrator.cancel_all_tasks()
                    return

                elif output_type == "status":
                    active = orchestrator.get_active_tasks()
                    print(f"\nActive tasks: {active}")
                    continue

                elif output_type.startswith("cancel "):
                    try:
                        task_id = int(output_type.split()[1])
                        if orchestrator.cancel_task(task_id):
                            print(f"Task {task_id} cancelled.")
                        else:
                            print(f"Task {task_id} not found.")
                    except (ValueError, IndexError):
                        print("Usage: cancel <task_id>")
                    continue

                elif output_type == "history":
                    try:
                        history = asyncio.run_coroutine_threadsafe(
                            orchestrator.get_request_history(10),
                            loop
                        ).result()
                        print("\nRecent Request History:")
                        for req in history:
                            print(f"ID: {req['id']}, Task: {req['task_id']}, Type: {req['output_type']}, Status: {req['status']}, Time: {req['created_at']}")
                    except Exception as e:
                        print(f"Error getting history: {e}")
                    continue

                elif output_type == "stats":
                    try:
                        stats = asyncio.run_coroutine_threadsafe(
                            orchestrator.get_stats(),
                            loop
                        ).result()
                        print("\nDatabase Statistics:")
                        for key, value in stats.items():
                            print(f"{key}: {value}")
                    except Exception as e:
                        print(f"Error getting stats: {e}")
                    continue

                elif output_type.startswith("details "):
                    try:
                        db_id = int(output_type.split()[1])
                        details = asyncio.run_coroutine_threadsafe(
                            orchestrator.get_request_details(db_id),
                            loop
                        ).result()
                        if details:
                            print(f"\nRequest Details (ID: {db_id}):")
                            for key, value in details.items():
                                if key == 'responses':
                                    print(f"{key}: {len(value)} responses")
                                    for resp in value:
                                        print(f"  - {resp['response_type']}: {resp['content'][:100]}...")
                                else:
                                    print(f"{key}: {value}")
                        else:
                            print(f"Request {db_id} not found.")
                    except (ValueError, IndexError):
                        print("Usage: details <database_id>")
                    except Exception as e:
                        print(f"Error getting details: {e}")
                    continue

                elif output_type not in OUTPUT_TYPES:
                    continue

            # Get topic (inferred from output type)
            topic = Topics.infer_topic_from_type(output_type)
            print(f"Topic: {topic} (inferred from output type)")

            # Get prompt
            prompt = input("Prompt: ").strip()
            if prompt.lower() in {"quit", "exit"}:
                print("\nShutting down...")
                orchestrator.cancel_all_tasks()
                return

            # Submit async request
            task_id = orchestrator.submit_request(loop, output_type, topic, prompt)
            print(f"Request submitted as task {task_id}")

        except KeyboardInterrupt:
            print("\nShutting down...")
            orchestrator.cancel_all_tasks()
            return
        except Exception as e:
            print(f"\nInput error: {e}")


# ── Entry point ───────────────────────────────────────────────────────────────

async def main():
    mode = input("Mode (local/kafka) [local]: ").strip().lower() or "local"
    print(f"Starting Command-AI in {mode} mode with async processing.")
    print("Type 'quit' or 'exit' to stop.")
    print("Type 'status' to see active tasks.")
    print("Type 'cancel <id>' to cancel a specific task.")
    print("Type 'history' to see recent request history.")
    print("Type 'stats' to see database statistics.")
    print("Type 'details <id>' to see details of a specific request.")

    orchestrator = AsyncOrchestrator(mode)

    # Start input thread
    loop = asyncio.get_running_loop()
    input_thread_obj = threading.Thread(
        target=input_thread,
        args=(orchestrator, loop),
        daemon=True
    )
    input_thread_obj.start()

    # Keep the main event loop running
    try:
        while True:
            await asyncio.sleep(1)  # Keep alive
            # Check if input thread is still alive
            if not input_thread_obj.is_alive():
                break
    except KeyboardInterrupt:
        print("\nShutting down...")
        orchestrator.cancel_all_tasks()

    print("Command-AI stopped.")


if __name__ == "__main__":
    asyncio.run(main())
