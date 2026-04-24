import asyncio
import json
import uuid
from aiokafka import AIOKafkaProducer, AIOKafkaConsumer
from aiokafka.errors import KafkaConnectionError
from kafka_config import BROKER

_KAFKA_RETRIES = 15
_KAFKA_RETRY_DELAY = 5


class KafkaMixin:
    _broker = BROKER

    async def publish(self, topic: str, payload: dict, request_id: str = None) -> str:
        rid = request_id or str(uuid.uuid4())
        producer = AIOKafkaProducer(bootstrap_servers=self._broker)
        await producer.start()
        try:
            msg = json.dumps({"request_id": rid, "payload": payload}).encode()
            await producer.send_and_wait(topic, msg)
        finally:
            await producer.stop()
        return rid

    async def consume(self, topic: str, group_id: str, handler):
        consumer = None
        for attempt in range(1, _KAFKA_RETRIES + 1):
            try:
                consumer = AIOKafkaConsumer(
                    topic,
                    bootstrap_servers=self._broker,
                    group_id=group_id,
                    auto_offset_reset="earliest",
                )
                await consumer.start()
                break
            except KafkaConnectionError as exc:
                if consumer is not None:
                    try:
                        await consumer.stop()
                    except Exception:
                        pass
                    consumer = None
                if attempt == _KAFKA_RETRIES:
                    raise RuntimeError(
                        f"[{group_id}] Could not connect to Kafka after {_KAFKA_RETRIES} attempts"
                    ) from exc
                print(f"[{group_id}] Kafka not ready (attempt {attempt}/{_KAFKA_RETRIES}), retrying in {_KAFKA_RETRY_DELAY}s...")
                await asyncio.sleep(_KAFKA_RETRY_DELAY)

        print(f"[{group_id}] listening on '{topic}'")
        try:
            async for msg in consumer:
                data = json.loads(msg.value)
                await handler(data["request_id"], data["payload"])
        finally:
            await consumer.stop()
