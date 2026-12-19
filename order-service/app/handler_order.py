import asyncio
from functools import partial
from uuid import uuid4

from pydantic import BaseModel, PositiveInt

from config import settings
from kafka import create_kafka_consumer, create_kafka_producer
from kafka_delivery import EventEnvelope, consume
from repositories import OrderTaxiRepository


class OrderEvent(BaseModel):
    order_id: PositiveInt


class OfferAccepted(OrderEvent):
    offer_id: PositiveInt
    driver_id: PositiveInt


TERMINAL_STATES = {
    "ride.cancelled": "cancelled",
    "payment.completed": "completed",
    "payment.failed": "payment_failed",
}


def validate_event(event: EventEnvelope):
    if event.event_type == "offer.accepted":
        OfferAccepted.model_validate(event.payload)
    elif event.event_type in TERMINAL_STATES:
        OrderEvent.model_validate(event.payload)
    else:
        raise ValueError("Unexpected order event")


async def decide_offer(repo: OrderTaxiRepository, offer: OfferAccepted):
    assigned = await repo.assign_driver(offer.order_id, offer.driver_id)
    current = assigned or await repo.get_by_id(offer.order_id)
    won = (
        current is not None
        and current.status in ("accepted", "in_progress")
        and current.driver_id == offer.driver_id
    )
    await repo.outbox(event_data={
        "broker": "kafka",
        "event_id": str(uuid4()),
        "event_type": "offer.decision",
        "payload": {
            **offer.model_dump(),
            "decision": "assigned" if won else "rejected",
        },
    })
    if assigned is not None:
        await repo.outbox(event_data={
            "broker": "rabbitmq",
            "event_id": str(uuid4()),
            "event_type": "ride.start",
            "payload": {
                "order_id": assigned.id,
                "driver_id": assigned.driver_id,
                "user_id": assigned.user_id,
                "price": str(assigned.price),
            },
        })


async def process_event(db_session_factory, event: EventEnvelope):
    async with db_session_factory.begin() as db:
        repo = OrderTaxiRepository(db)
        if not await repo.try_claim_event(event.event_id):
            return
        if event.event_type == "offer.accepted":
            await decide_offer(repo, OfferAccepted.model_validate(event.payload))
        else:
            await repo.update_order_status(
                order_id=OrderEvent.model_validate(event.payload).order_id,
                expected_status=("accepted", "in_progress"),
                new_status=TERMINAL_STATES[event.event_type],
            )


async def order_worker(db_session_factory, ready: asyncio.Event):
    consumer = create_kafka_consumer(
        ["offer.accepted", *TERMINAL_STATES], "order",
        bootstrap_servers=settings.DATABASE_URL_kafka,
    )
    producer = create_kafka_producer(settings.DATABASE_URL_kafka)
    await consume(
        consumer, producer, partial(process_event, db_session_factory), ready,
        validate_event=validate_event,
    )


if __name__ == "__main__":
    from database import AsyncSessionLocal

    asyncio.run(order_worker(AsyncSessionLocal, asyncio.Event()))
