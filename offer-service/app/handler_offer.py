import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker

from config import settings
from kafka import create_kafka_consumer, create_kafka_producer
from kafka_delivery import EventEnvelope, consume
from repositories import OfferRepository
from schemas import OrderCancelled, OrderForOffer


def validate_event(event: EventEnvelope) -> OrderForOffer | OrderCancelled:
    if event.event_type == "offer.events":
        return OrderForOffer.model_validate(event.payload)
    if event.event_type == "order.cancelled":
        return OrderCancelled.model_validate(event.payload)
    raise ValueError("Unexpected event type for offer-service")


async def offer_worker(db_session_factory: async_sessionmaker, ready: asyncio.Event):
    consumer = create_kafka_consumer(
        ["offer.events", "order.cancelled"],
        "offer",
        bootstrap_servers=settings.DATABASE_URL_kafka,
    )
    producer = create_kafka_producer(settings.DATABASE_URL_kafka)

    async def process_event(event: EventEnvelope):
        order = validate_event(event)
        async with db_session_factory.begin() as db:
            repo = OfferRepository(db)
            if not await repo.try_claim_event(event.event_id):
                return
            if isinstance(order, OrderForOffer):
                await repo.process_offer_event(order)
            else:
                await repo.cancel_order_offers(order.order_id)

    await consume(consumer, producer, process_event, ready, validate_event=validate_event)


if __name__ == "__main__":
    from database import AsyncSessionLocal

    asyncio.run(offer_worker(AsyncSessionLocal, asyncio.Event()))
