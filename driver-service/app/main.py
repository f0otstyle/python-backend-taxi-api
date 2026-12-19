from fastapi import FastAPI
from functools import partial
from database import AsyncSessionLocal, create_tables, engine
from handler_driver import driver_worker
from outbox import OutboxPatt
from routing import router
from redis.exceptions import RedisError
from microservice_runtime import outbox_metrics, readiness, service_lifespan
from service import geo_index


redis = geo_index.redis


async def check_redis():
    try:
        await redis.ping()
    except RedisError as exc:
        raise OSError("Redis unavailable") from exc

lifespan = service_lifespan(
    create_tables, engine,
    workers=(partial(driver_worker, AsyncSessionLocal), OutboxPatt(AsyncSessionLocal).outbox),
    checks=(check_redis,),
    close=(redis.aclose,),
)
app = FastAPI(title="Driver Service", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.add_api_route("/ready", readiness, tags=["Health"])
app.add_api_route("/metrics", outbox_metrics, include_in_schema=False)


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok", "service": "driver"}
