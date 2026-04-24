import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from agents.text_agent import TextAgent
from agents.kafka_mixin import KafkaMixin
from kafka_config import Topics


class TextService(KafkaMixin):
    async def handle(self, request_id: str, payload: dict):
        print(f"[TextService] {request_id[:8]}")
        response = await TextAgent().run(payload["topic"], payload["prompt"])
        await self.publish(Topics.PIPELINE_DONE, {
            "output_type": "text",
            "response": response,
        }, request_id=request_id)

    async def serve(self):
        await self.consume(Topics.TEXT_REQUEST, "text-service", self.handle)


if __name__ == "__main__":
    asyncio.run(TextService().serve())
