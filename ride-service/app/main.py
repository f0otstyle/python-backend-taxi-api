# Точка входа ride-service: uvicorn main:app
# Один lifespan: create_tables + create_topics из database.py, запуск
# rabbit-воркера и outbox-релея, dispose движка на выходе.
from functools import partial

from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from database import (AsyncSessionLocal,
                      create_tables,
                      engine,
                      get_session)
from handler_ride import ride_worker
from microservice_runtime import outbox_metrics, readiness, service_lifespan
from outbox import OutboxPatt
from schemas import RideResponseSchema
from security import get_current_user_id
from service import RideService

router = APIRouter(prefix="/taxi", tags=["Rides"])


@router.post(
    "/{order_id}/start",
    status_code=200,
    response_model=RideResponseSchema,
)
async def start_taxi_drive(
    order_id: int,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    """Начать поездку: пассажир подтверждает, что водитель на месте."""
    service = RideService(db=session)
    return await service.start_trip(
        order_id=order_id,
        user_id=user_id,
    )


@router.post(
    "/{order_id}/cancel",
    status_code=200,
    response_model=RideResponseSchema,
)
async def cancel_taxi_drive(
    order_id: int,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    """Отменить поездку (пассажир): событие ride.cancelled уйдёт в order-service."""
    service = RideService(db=session)
    return await service.cancel_trip(
        order_id=order_id,
        user_id=user_id,
    )


@router.post(
    "/{order_id}/finish",
    status_code=200,
    response_model=RideResponseSchema,
)
async def finish_taxi_drive(
    order_id: int,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    """Завершить поездку: событие payment.events уйдёт в payment-service."""
    service = RideService(db=session)
    return await service.finish_ride(
        order_id=order_id,
        user_id=user_id,
    )


@router.get("/{order_id}/ride", response_model=RideResponseSchema)
async def get_ride(
    order_id: int,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    return await RideService(db=session).get_ride(order_id=order_id, user_id=user_id)


lifespan = service_lifespan(
    create_tables, engine,
    workers=(partial(ride_worker, AsyncSessionLocal), OutboxPatt(AsyncSessionLocal).outbox),
)
app = FastAPI(title="Ride Service", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.add_api_route("/ready", readiness, tags=["Health"])
app.add_api_route("/metrics", outbox_metrics, include_in_schema=False)


@app.get("/health", tags=["Health"])
async def health():
    """Health-check ride-service."""
    return {"status": "ok", "service": "ride"}
