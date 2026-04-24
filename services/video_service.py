import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from agents.video_agent import VideoAgent
from agents.kafka_mixin import KafkaMixin
from kafka_config import Topics


class VideoService(KafkaMixin):
    async def handle(self, request_id: str, payload: dict):
        print(f"[VideoService] {request_id[:8]}")
        video_path = await VideoAgent().run(
            payload["topic"],
            payload["prompt"],
            output_path=f"{request_id}.mp4",
        )
        await self.publish(Topics.PIPELINE_DONE, {
            "output_type": "video",
            "video_path": video_path,
        }, request_id=request_id)

    async def serve(self):
        await self.consume(Topics.VIDEO_REQUEST, "video-service", self.handle)


if __name__ == "__main__":
    asyncio.run(VideoService().serve())
