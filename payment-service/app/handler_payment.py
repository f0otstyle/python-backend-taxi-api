import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker

from config import settings
from kafka import create_kafka_consumer, create_kafka_producer
from kafka_delivery import consume
from repositories import PaymentRepository
from schemas import PaymentCommand
from service import PaymentService


def validate_event(event) -> None:
    if event.event_type != "payment.events":
        raise ValueError("Invalid payment event type")
    PaymentCommand.model_validate(event.payload)


async def payment_worker(db_session_factory: async_sessionmaker, ready: asyncio.Event):
    consumer = create_kafka_consumer(
        ["payment.events"],
        "payment",
        bootstrap_servers=settings.DATABASE_URL_kafka,
    )
    producer = create_kafka_producer(settings.DATABASE_URL_kafka)

    async def process_event(event) -> None:
        async with db_session_factory.begin() as db:
            repo = PaymentRepository(db)
            if await repo.try_claim_event(event.event_id):
                await PaymentService(db).payment(event.payload)

    await consume(consumer, producer, process_event, ready, validate_event=validate_event)


if __name__ == "__main__":
    from database import AsyncSessionLocal

    asyncio.run(payment_worker(AsyncSessionLocal, asyncio.Event()))
