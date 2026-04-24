import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from agents.audio_agent import AudioAgent
from agents.kafka_mixin import KafkaMixin
from kafka_config import Topics


class AudioService(KafkaMixin):
    async def handle(self, request_id: str, payload: dict):
        print(f"[AudioService] {request_id[:8]}")
        audio_path = await AudioAgent().run(
            payload["topic"],
            payload["prompt"],
            output_path=f"{request_id}.wav",
        )
        await self.publish(Topics.PIPELINE_DONE, {
            "output_type": "audio",
            "audio_path": audio_path,
        }, request_id=request_id)

    async def serve(self):
        await self.consume(Topics.AUDIO_REQUEST, "audio-service", self.handle)


if __name__ == "__main__":
    asyncio.run(AudioService().serve())
