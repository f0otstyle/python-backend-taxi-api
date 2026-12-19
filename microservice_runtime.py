import asyncio
from contextlib import asynccontextmanager

from fastapi import HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from logging_log import logger


async def supervise(run, ready: asyncio.Event):
    while True:
        try:
            await run(ready)
        except Exception as exc:
            logger.error("Background worker stopped (%s)", type(exc).__name__)
        finally:
            ready.clear()
        await asyncio.sleep(3)


def service_lifespan(initialize, engine, *, workers=(), checks=(), close=()):
    @asynccontextmanager
    async def lifespan(app):
        readiness_flags = [asyncio.Event() for _ in workers]
        app.state.required_workers = readiness_flags
        app.state.readiness_checks = checks
        app.state.engine = engine
        tasks = []
        try:
            await initialize()
            tasks = [
                asyncio.create_task(supervise(worker, ready))
                for worker, ready in zip(workers, readiness_flags, strict=True)
            ]
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            try:
                await asyncio.gather(*(shutdown() for shutdown in close))
            finally:
                await engine.dispose()

    return lifespan


async def readiness(request: Request):
    state = request.app.state
    if not hasattr(state, "engine") or any(
        not flag.is_set() for flag in state.required_workers
    ):
        raise HTTPException(503, "Сервис запускается или выполняет восстановление")

    try:
        async with asyncio.timeout(2):
            async with state.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            for check in state.readiness_checks:
                await check()
    except (TimeoutError, SQLAlchemyError, OSError) as exc:
        raise HTTPException(503, "Обязательная зависимость недоступна") from exc

    return {"status": "ready"}


async def outbox_metrics(request: Request):
    try:
        async with asyncio.timeout(2):
            async with request.app.state.engine.connect() as conn:
                pending, age = (await conn.execute(text("""
                    SELECT count(*),
                           coalesce(extract(epoch FROM (now() - min(created_at))), 0)
                    FROM outbox
                    WHERE published IS FALSE
                """))).one()
    except (TimeoutError, SQLAlchemyError, OSError) as exc:
        raise HTTPException(503, "Метрики временно недоступны") from exc

    return PlainTextResponse(
        "# TYPE taxi_outbox_pending gauge\n"
        f"taxi_outbox_pending {pending}\n"
        "# TYPE taxi_outbox_oldest_age_seconds gauge\n"
        f"taxi_outbox_oldest_age_seconds {max(age, 0):.3f}\n"
    )
