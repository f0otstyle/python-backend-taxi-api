import asyncio

from aiokafka import AIOKafkaConsumer
from sqlalchemy.ext.asyncio import async_sessionmaker

from config import settings
from kafka import create_kafka_producer
from kafka_delivery import EventEnvelope, consume
from repositories import DriversRepository
from schemas import OfferDecision, OfferSearch, SearchClosed
from service import DriverService

EVENT_SCHEMAS = {
    "offer.search": OfferSearch,
    "offer.decision": OfferDecision,
    "order.cancelled": SearchClosed,
    "ride.cancelled": SearchClosed,
    "ride.finished": SearchClosed,
}


def validate_event(event: EventEnvelope) -> None:
    schema = EVENT_SCHEMAS.get(event.event_type)
    if schema is None:
        raise ValueError(f"Unexpected driver event: {event.event_type}")
    schema.model_validate(event.payload)


async def driver_worker(db_session_factory: async_sessionmaker, ready: asyncio.Event):
    consumer = AIOKafkaConsumer(
        *EVENT_SCHEMAS,
        bootstrap_servers=settings.DATABASE_URL_kafka,
        group_id="drivers",
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    producer = create_kafka_producer(settings.DATABASE_URL_kafka)

    async def process_event(event: EventEnvelope) -> None:
        payload = EVENT_SCHEMAS[event.event_type].model_validate(event.payload)
        async with db_session_factory.begin() as db:
            repo = DriversRepository(db)
            if not await repo.try_claim_event(event.event_id):
                return

            await repo.lock_offer_search(payload.order_id)
            if isinstance(payload, OfferSearch):
                await DriverService(db).handle_incoming_offer(payload)
            elif isinstance(payload, OfferDecision):
                await repo.apply_offer_decision(**payload.model_dump())
            else:
                outcome = "completed" if event.event_type == "ride.finished" else "cancelled"
                await repo.finish_offer_search(payload.order_id, outcome, payload.driver_id)

    await consume(consumer, producer, process_event, ready, validate_event=validate_event)
