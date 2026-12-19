from contextlib import asynccontextmanager
from functools import partial

import httpx
from fastapi import FastAPI

from config import settings
from database import AsyncSessionLocal, create_tables, engine
from handler_offer import offer_worker
from outbox import OutboxPatt
from microservice_runtime import outbox_metrics, readiness, service_lifespan
from routing import router


worker_lifespan = service_lifespan(
    create_tables, engine,
    workers=(partial(offer_worker, AsyncSessionLocal), OutboxPatt(AsyncSessionLocal).outbox),
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(
        base_url=settings.ORDER_SERVICE_URL, timeout=3.0, trust_env=False,
    ) as order_client:
        app.state.order_client = order_client
        async with worker_lifespan(app):
            yield


app = FastAPI(title="Offer Service", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.add_api_route("/ready", readiness, tags=["Health"])
app.add_api_route("/metrics", outbox_metrics, include_in_schema=False)


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok", "service": "offer"}
