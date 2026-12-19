from fastapi import FastAPI
from database import create_tables, engine
from routing import router
from redis.exceptions import RedisError
from rate_limit import get_rate_limiter
from microservice_runtime import readiness, service_lifespan


redis = get_rate_limiter().redis


async def check_redis():
    try:
        await redis.ping()
    except RedisError as exc:
        raise OSError("Redis unavailable") from exc

lifespan = service_lifespan(
    create_tables, engine,
    checks=(check_redis,),
    close=(redis.aclose,),
)
app = FastAPI(title="Auth Service", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.add_api_route("/ready", readiness, tags=["Health"])


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok", "service": "auth"}
