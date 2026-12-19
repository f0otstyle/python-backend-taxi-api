import asyncio
from collections.abc import Awaitable, Callable

from aiokafka import TopicPartition
from pydantic import BaseModel, Field, ValidationError

from logging_log import logger


INVALID_EVENTS_TOPIC = "taxi.invalid-events"


class EventEnvelope(BaseModel):
    event_id: str = Field(min_length=1, max_length=128)
    event_type: str = Field(min_length=1, max_length=100)
    payload: dict


async def consume(
    consumer,
    producer,
    process_event: Callable[[EventEnvelope], Awaitable[None]],
    ready: asyncio.Event,
    *,
    validate_event: Callable[[EventEnvelope], None],
):
    """Commit a partition only after a database commit or confirmed quarantine."""
    async with consumer, producer:
        ready.set()
        try:
            async for record in consumer:
                try:
                    event = EventEnvelope.model_validate_json(record.value)
                    if not event.event_id.strip() or event.event_type != record.topic:
                        raise ValueError("Invalid event ID or event type")
                    validate_event(event)
                except (ValueError, ValidationError):
                    await producer.send_and_wait(
                        INVALID_EVENTS_TOPIC,
                        value={
                            "topic": record.topic,
                            "partition": record.partition,
                            "offset": record.offset,
                        },
                    )
                else:
                    for delay in (1, 3):
                        try:
                            await process_event(event)
                        except Exception:
                            ready.clear()
                            logger.warning(
                                "Retrying Kafka event topic=%s partition=%s offset=%s",
                                record.topic, record.partition, record.offset,
                            )
                            await asyncio.sleep(delay)
                        else:
                            break
                    else:
                        await process_event(event)

                partition = TopicPartition(record.topic, record.partition)
                await consumer.commit({partition: record.offset + 1})
                ready.set()
        finally:
            ready.clear()
