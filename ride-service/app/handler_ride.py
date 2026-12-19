import asyncio
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker

from logging_log import logger
from rabbitmq import (
    DLQ_ROUTING_KEY,
    DLX_EXCHANGE,
    connect_rabbitmq,
    declare_dlx_exchange,
    declare_dlx_queue,
    setup_channel,
)
from repositories import RideRepository
from schemas import RideStartCommand
from service import RideService


class RideStartEvent(BaseModel):
    event_id: str = Field(min_length=1, max_length=128)
    event_type: Literal["ride.start"]
    payload: RideStartCommand


async def ride_worker(db_session_factory: async_sessionmaker, ready: asyncio.Event):
    connection = await connect_rabbitmq()
    connection.close_callbacks.add(lambda *_: ready.clear())
    connection.reconnect_callbacks.add(lambda *_: ready.set())
    try:
        async with connection:
            channel, exchange = await setup_channel(connection)
            dlx = await declare_dlx_exchange(channel)
            await declare_dlx_queue(channel, dlx)
            queue = await channel.declare_queue(
                "ride_commands_queue",
                durable=True,
                arguments={
                    "x-queue-type": "quorum",
                    "x-dead-letter-exchange": DLX_EXCHANGE,
                    "x-dead-letter-routing-key": DLQ_ROUTING_KEY,
                },
            )
            # У существующей очереди могли остаться старые привязки.
            await queue.unbind(exchange, routing_key="ride.cancel")
            await queue.unbind(exchange, routing_key="ride.finish")
            await queue.bind(exchange, routing_key="ride.start")

            async with queue.iterator() as messages:
                ready.set()
                async for message in messages:
                    try:
                        event = RideStartEvent.model_validate_json(message.body)
                        if not event.event_id.strip() or (
                            message.message_id and message.message_id != event.event_id
                        ):
                            raise ValueError("Mismatched command identifier")
                    except (ValidationError, ValueError):
                        logger.warning("Некорректная команда создания поездки отправлена в DLQ")
                        await message.reject(requeue=False)
                        continue

                    try:
                        async with db_session_factory.begin() as db:
                            repo = RideRepository(db)
                            if await repo.try_claim_event(event.event_id):
                                await RideService(db).create_ride_from_command(event.payload)
                    except Exception as exc:
                        ready.clear()
                        logger.error(
                            "Не удалось записать команду создания поездки (%s)",
                            type(exc).__name__,
                        )
                        await asyncio.sleep(1)
                        await message.nack(requeue=True)
                    else:
                        await message.ack()
                        ready.set()
    finally:
        ready.clear()
