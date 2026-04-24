import redis
import json
import asyncio
from datetime import datetime
from typing import Optional, Dict, Any
import os


class RequestDatabase:
    """Redis-based database manager for storing requests and responses"""

    def __init__(self, host: str = None, port: int = 6379, db: int = 0):
        if host is None:
            host = os.getenv("REDIS_HOST", "localhost")
        # String client for all metadata
        self.redis_client = redis.Redis(host=host, port=port, db=db, decode_responses=True)
        # Binary client for blob storage (audio/video/image bytes)
        self.redis_binary = redis.Redis(host=host, port=port, db=db, decode_responses=False)
        self._init_redis()

    def _init_redis(self):
        """Initialize Redis data structures and indexes"""
        # Test connection
        try:
            self.redis_client.ping()
            print("✓ Connected to Redis")
        except redis.ConnectionError:
            print("[WARNING] Redis not available. Using in-memory fallback.")
            # Could implement in-memory fallback here if needed

        # Initialize counters if not exist
        if not self.redis_client.exists("stats:total_requests"):
            self.redis_client.set("stats:total_requests", 0)
        if not self.redis_client.exists("stats:total_responses"):
            self.redis_client.set("stats:total_responses", 0)

        # Initialize status counters
        for status in ["pending", "processing", "completed", "failed"]:
            key = f"stats:status:{status}"
            if not self.redis_client.exists(key):
                self.redis_client.set(key, 0)

    def _get_next_id(self, key: str) -> int:
        """Get next auto-increment ID for a key"""
        return self.redis_client.incr(f"{key}:counter")

    async def create_request(self, task_id: int, request_id: Optional[str],
                           output_type: str, topic: str, prompt: str, mode: str) -> int:
        """Create a new request record"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._create_request_sync,
                                        task_id, request_id, output_type, topic, prompt, mode)

    def _create_request_sync(self, task_id: int, request_id: Optional[str],
                           output_type: str, topic: str, prompt: str, mode: str) -> int:
        """Synchronous version of create_request"""
        request_db_id = self._get_next_id("request")

        now = datetime.now().isoformat()
        request_data = {
            "id": request_db_id,
            "task_id": task_id,
            "request_id": request_id or "",
            "output_type": output_type,
            "topic": topic,
            "prompt": prompt,
            "mode": mode,
            "status": "pending",
            "created_at": now,
            "started_at": "",
            "completed_at": "",
            "error_message": ""
        }

        # Store request as hash
        request_key = f"request:{request_db_id}"
        self.redis_client.hset(request_key, mapping=request_data)

        # Add to indexes
        self.redis_client.zadd("requests:created", {str(request_db_id): datetime.now().timestamp()})
        self.redis_client.sadd(f"requests:status:pending", request_db_id)

        # Update stats
        self.redis_client.incr("stats:total_requests")

        return request_db_id

    async def update_request_status(self, request_db_id: int, status: str,
                                  error_message: Optional[str] = None):
        """Update request status"""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._update_request_status_sync,
                                 request_db_id, status, error_message)

    def _update_request_status_sync(self, request_db_id: int, status: str,
                                  error_message: Optional[str] = None):
        """Synchronous version of update_request_status"""
        request_key = f"request:{request_db_id}"

        # Get current status for index management
        current_status = self.redis_client.hget(request_key, "status")

        now = datetime.now().isoformat()

        with self.redis_client.pipeline() as pipe:
            if status == 'processing':
                pipe.hset(request_key, mapping={
                    "status": status,
                    "started_at": now,
                    "error_message": ""
                })
            elif status in ['completed', 'failed']:
                pipe.hset(request_key, mapping={
                    "status": status,
                    "completed_at": now,
                    "error_message": error_message or ""
                })
            else:
                pipe.hset(request_key, mapping={
                    "status": status,
                    "error_message": error_message or ""
                })

            # Update indexes atomically
            if current_status:
                pipe.srem(f"requests:status:{current_status}", request_db_id)
            pipe.sadd(f"requests:status:{status}", request_db_id)

            # Update status counters
            if current_status:
                pipe.decr(f"stats:status:{current_status}")
            pipe.incr(f"stats:status:{status}")

            pipe.execute()

    async def save_response(self, request_db_id: int, response_type: str,
                          content: str, metadata: Optional[Dict[str, Any]] = None) -> int:
        """Save a response for a request and return the response id."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._save_response_sync,
                                          request_db_id, response_type, content, metadata)

    def _save_response_sync(self, request_db_id: int, response_type: str,
                          content: str, metadata: Optional[Dict[str, Any]] = None):
        """Synchronous version of save_response"""
        response_id = self._get_next_id("response")

        now = datetime.now().isoformat()
        response_data = {
            "id": response_id,
            "request_id": request_db_id,
            "response_type": response_type,
            "content": content,
            "metadata": json.dumps(metadata) if metadata else "",
            "created_at": now
        }

        # Store response as hash
        response_key = f"response:{response_id}"
        self.redis_client.hset(response_key, mapping=response_data)

        # Add to request's response set
        self.redis_client.sadd(f"request:{request_db_id}:responses", response_id)

        # Add to response indexes
        self.redis_client.zadd("responses:created", {str(response_id): datetime.now().timestamp()})
        self.redis_client.sadd(f"responses:type:{response_type}", response_id)

        # Update stats
        self.redis_client.incr("stats:total_responses")
        return response_id

    async def save_response_ranking(self, response_id: int, rank: int, score: int, reasoning: str):
        """Store ranking position, score and reasoning on a response record."""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._save_response_ranking_sync,
                                   response_id, rank, score, reasoning)

    def _save_response_ranking_sync(self, response_id: int, rank: int, score: int, reasoning: str):
        self.redis_client.hset(f"response:{response_id}", mapping={
            "rank": rank,
            "rank_score": score,
            "rank_reasoning": reasoning,
        })

    async def save_blob(self, response_id: int, data: bytes, mime_type: str):
        """Store raw binary content (audio/video/image) alongside a response record."""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._save_blob_sync, response_id, data, mime_type)

    def _save_blob_sync(self, response_id: int, data: bytes, mime_type: str):
        # Store binary data under a SEPARATE key so hgetall on response:{id}
        # (string client) never encounters non-UTF-8 bytes.
        blob_key = f"blob:{response_id}"
        self.redis_binary.hset(blob_key, mapping={
            b"blob_data": data,
            b"blob_mime": mime_type.encode(),
            b"blob_size": str(len(data)).encode(),
        })
        # Record size + mime on the string-client response record (safe metadata only)
        self.redis_client.hset(f"response:{response_id}", mapping={
            "blob_mime": mime_type,
            "blob_size": len(data),
        })

    async def get_blob(self, response_id: int) -> Optional[tuple[bytes, str]]:
        """Return (bytes, mime_type) for a stored blob, or None if not found."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_blob_sync, response_id)

    def _get_blob_sync(self, response_id: int) -> Optional[tuple]:
        blob_key = f"blob:{response_id}"
        data = self.redis_binary.hget(blob_key, b"blob_data")
        mime = self.redis_binary.hget(blob_key, b"blob_mime")
        if data is None:
            return None
        return data, (mime.decode() if mime else "application/octet-stream")

    async def get_request_history(self, limit: int = 50, offset: int = 0) -> list:
        """Get recent request history"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_request_history_sync, limit, offset)

    def _get_request_history_sync(self, limit: int = 50, offset: int = 0) -> list:
        """Synchronous version of get_request_history"""
        # Get recent request IDs from sorted set (most recent first)
        request_ids = self.redis_client.zrevrange("requests:created", offset, offset + limit - 1)

        results = []
        for request_id in request_ids:
            request_data = self.redis_client.hgetall(f"request:{request_id}")
            if request_data:
                # Add response count
                response_count = self.redis_client.scard(f"request:{request_id}:responses")
                request_data["response_count"] = response_count
                results.append(request_data)

        return results

    async def get_request_details(self, request_db_id: int) -> Optional[Dict[str, Any]]:
        """Get detailed information about a specific request"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_request_details_sync, request_db_id)

    def _get_request_details_sync(self, request_db_id: int) -> Optional[Dict[str, Any]]:
        """Synchronous version of get_request_details"""
        request_key = f"request:{request_db_id}"
        request_data = self.redis_client.hgetall(request_key)

        if not request_data:
            return None

        # Deserialise JSON fields
        if request_data.get("planned_output_types"):
            try:
                request_data["planned_output_types"] = json.loads(request_data["planned_output_types"])
            except json.JSONDecodeError:
                request_data["planned_output_types"] = []

        # Get responses
        response_ids = self.redis_client.smembers(f"request:{request_db_id}:responses")
        responses = []

        for response_id in response_ids:
            response_data = self.redis_client.hgetall(f"response:{response_id}")
            if response_data:
                # Parse metadata JSON
                if response_data.get("metadata"):
                    try:
                        response_data["metadata"] = json.loads(response_data["metadata"])
                    except json.JSONDecodeError:
                        response_data["metadata"] = {}
                else:
                    response_data["metadata"] = {}
                responses.append(response_data)

        # Sort by rank ascending (rank 1 = best); unranked responses go last
        responses.sort(key=lambda r: int(r.get("rank") or 9999))
        request_data["responses"] = responses
        return request_data

    async def get_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_stats_sync)

    def _get_stats_sync(self) -> Dict[str, Any]:
        """Synchronous version of get_stats"""
        stats = {
            "total_requests": int(self.redis_client.get("stats:total_requests") or 0),
            "total_responses": int(self.redis_client.get("stats:total_responses") or 0),
            "status_counts": {},
            "database_size_mb": 0  # Redis doesn't have a simple file size
        }

        # Get status counts
        status_keys = self.redis_client.keys("stats:status:*")
        for key in status_keys:
            status = key.split(":")[-1]
            count = int(self.redis_client.get(key) or 0)
            stats["status_counts"][status] = count

        # Estimate memory usage (rough approximation)
        try:
            info = self.redis_client.info("memory")
            stats["database_size_mb"] = info.get("used_memory", 0) / (1024 * 1024)
        except Exception:
            stats["database_size_mb"] = 0

        return stats

    async def cleanup_old_requests(self, days: int = 30):
        """Clean up old completed requests (keep recent ones)"""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._cleanup_old_requests_sync, days)

    def _cleanup_old_requests_sync(self, days: int):
        """Synchronous version of cleanup_old_requests"""
        cutoff_timestamp = datetime.now().timestamp() - (days * 24 * 60 * 60)

        # Find old completed requests
        old_request_ids = self.redis_client.zrangebyscore("requests:created", 0, cutoff_timestamp)

        for request_id in old_request_ids:
            request_key = f"request:{request_id}"

            # Check if it's completed
            status = self.redis_client.hget(request_key, "status")
            if status == "completed":
                # Delete responses
                response_ids = self.redis_client.smembers(f"request:{request_id}:responses")
                for response_id in response_ids:
                    resp_type = self.redis_client.hget(f"response:{response_id}", "response_type")
                    self.redis_client.delete(f"response:{response_id}")
                    if resp_type:
                        self.redis_client.srem(f"responses:type:{resp_type}", response_id)

                # Delete request
                self.redis_client.delete(request_key)
                self.redis_client.srem(f"requests:status:completed", request_id)
                self.redis_client.zrem("requests:created", request_id)

                # Update counters
                self.redis_client.decr("stats:total_requests")
                self.redis_client.decr("stats:status:completed")

                # Update response count
                response_count = len(response_ids)
                self.redis_client.decrby("stats:total_responses", response_count)

    async def update_request_plan(self, request_db_id: int, output_types: list,
                                   enhanced_prompt: str, reasoning: str):
        """Store QueryPlanner results on the request record."""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._update_request_plan_sync,
                                   request_db_id, output_types, enhanced_prompt, reasoning)

    def _update_request_plan_sync(self, request_db_id: int, output_types: list,
                                   enhanced_prompt: str, reasoning: str):
        self.redis_client.hset(f"request:{request_db_id}", mapping={
            "planned_output_types": json.dumps(output_types),
            "enhanced_prompt": enhanced_prompt,
            "planning_reasoning": reasoning,
        })

    async def get_request(self, request_db_id: int) -> Optional[Dict[str, Any]]:
        """Get a single request by ID (alias for get_request_details without responses)"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_request_sync, request_db_id)

    def _get_request_sync(self, request_db_id: int) -> Optional[Dict[str, Any]]:
        request_data = self.redis_client.hgetall(f"request:{request_db_id}")
        return request_data if request_data else None

    async def list_requests(self, limit: int = 50, offset: int = 0) -> list:
        """List requests with pagination"""
        return await self.get_request_history(limit=limit, offset=offset)

    async def delete_request(self, request_db_id: int) -> bool:
        """Delete a request and all its responses"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._delete_request_sync, request_db_id)

    def _delete_request_sync(self, request_db_id: int) -> bool:
        request_key = f"request:{request_db_id}"
        if not self.redis_client.exists(request_key):
            return False

        status = self.redis_client.hget(request_key, "status")

        response_ids = self.redis_client.smembers(f"request:{request_db_id}:responses")
        with self.redis_client.pipeline() as pipe:
            for response_id in response_ids:
                resp_type = self.redis_client.hget(f"response:{response_id}", "response_type")
                pipe.delete(f"response:{response_id}")
                if resp_type:
                    pipe.srem(f"responses:type:{resp_type}", response_id)
                pipe.zrem("responses:created", response_id)
            pipe.delete(f"request:{request_db_id}:responses")
            pipe.delete(request_key)
            pipe.zrem("requests:created", request_db_id)
            if status:
                pipe.srem(f"requests:status:{status}", request_db_id)
                pipe.decr(f"stats:status:{status}")
            pipe.decr("stats:total_requests")
            pipe.decrby("stats:total_responses", len(response_ids))
            pipe.execute()

        return True


# Global database instance
db = RequestDatabase()
