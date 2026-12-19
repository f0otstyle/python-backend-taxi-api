import asyncio
from contextlib import AsyncExitStack

from logging_log import logger


async def relay_outbox(
    db_session_factory,
    repository,
    producer,
    ready: asyncio.Event,
    *,
    connect_rabbit=None,
    setup_channel=None,
    publish_rabbit=None,
):
    """Claim one row per transaction and record delivery after broker confirmation."""
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(producer)
        exchange = None
        if connect_rabbit is not None:
            connection = await stack.enter_async_context(await connect_rabbit())
            _, exchange = await setup_channel(connection)
        ready.set()
        try:
            while True:
                async with db_session_factory.begin() as db:
                    repo = repository(db)
                    rows = await repo.get_outbox()
                    if rows:
                        row, = rows
                        payload = row.payload
                        envelope = {
                            "event_id": row.event_id,
                            "event_type": row.event_type,
                            "payload": payload,
                        }
                        async with asyncio.timeout(10):
                            if row.broker == "kafka":
                                order_id = payload.get("order_id", payload.get("id"))
                                key = str(order_id) if order_id is not None else row.event_id
                                await producer.send_and_wait(row.event_type, key=key, value=envelope)
                            elif row.broker == "rabbitmq" and exchange is not None:
                                await publish_rabbit(
                                    exchange, row.event_type, envelope, row.event_id
                                )
                            else:
                                raise ValueError(f"Unknown broker for outbox row {row.id}")
                        await repo.mark_as_published(row.id)
                if not rows:
                    await asyncio.sleep(0.5)
        except Exception as exc:
            logger.warning("Outbox publication will retry (%s)", type(exc).__name__)
            raise
        finally:
            ready.clear()
