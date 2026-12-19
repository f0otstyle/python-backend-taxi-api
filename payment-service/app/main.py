from fastapi import FastAPI
from functools import partial
from database import AsyncSessionLocal, create_tables, engine
from handler_payment import payment_worker
from outbox import OutboxPatt
from routing import router
from microservice_runtime import outbox_metrics, readiness, service_lifespan


lifespan = service_lifespan(
    create_tables, engine,
    workers=(partial(payment_worker, AsyncSessionLocal), OutboxPatt(AsyncSessionLocal).outbox),
)
app = FastAPI(title="Payment Service", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.add_api_route("/ready", readiness, tags=["Health"])
app.add_api_route("/metrics", outbox_metrics, include_in_schema=False)


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok", "service": "payment"}
