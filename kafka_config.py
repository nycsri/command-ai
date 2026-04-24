import os


BROKER = os.getenv("KAFKA_BROKER", "localhost:9092")

OUTPUT_TYPES = ("text", "audio", "video", "vision")

class Topics:
    TEXT_REQUEST   = "command-ai.text.request"
    AUDIO_REQUEST  = "command-ai.audio.request"
    VIDEO_REQUEST  = "command-ai.video.request"
    VISION_REQUEST = "command-ai.vision.request"
    PIPELINE_DONE  = "command-ai.pipeline.done"

    @classmethod
    def request_topic(cls, output_type: str) -> str:
        """Map output type to Kafka request topic"""
        topic_map = {
            "text":   cls.TEXT_REQUEST,
            "audio":  cls.AUDIO_REQUEST,
            "video":  cls.VIDEO_REQUEST,
            "vision": cls.VISION_REQUEST,
        }
        return topic_map.get(output_type, cls.TEXT_REQUEST)

    @classmethod
    def infer_topic_from_type(cls, output_type: str) -> str:
        """Infer context topic from output type"""
        topic_map = {
            "text": "text",
            "audio": "audio",
            "video": "video",
            "vision": "vision",
        }
        return topic_map.get(output_type.lower(), "general")
