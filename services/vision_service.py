import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from agents.vision_agent import VisionAgent
from agents.kafka_mixin import KafkaMixin
from kafka_config import Topics


class VisionService(KafkaMixin):
    def __init__(self):
        self._agent = None

    def _get_agent(self):
        if self._agent is None:
            self._agent = VisionAgent()
        return self._agent

    async def handle(self, request_id: str, payload: dict):
        task = payload.get("task", "describe")
        image_path = payload["prompt"]
        print(f"[VisionService] {request_id[:8]} - task={task}")
        result = await self._get_agent().run(task, image_path)
        print(f"[VisionService] {request_id[:8]} - done")
        await self.publish(Topics.PIPELINE_DONE, {
            "output_type": "vision",
            "vision_output": result,
        }, request_id=request_id)

    async def serve(self):
        await self.consume(Topics.VISION_REQUEST, "vision-service", self.handle)


if __name__ == "__main__":
    asyncio.run(VisionService().serve())
