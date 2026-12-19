from decimal import Decimal
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime


class OrderStatus(str, Enum):
    """Статусы жизненного цикла заказа такси (совпадают с server_default "created")."""
    CREATED = "created"
    IN_PROGRESS = "in_progress"
    ACCEPTED = "accepted"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    PAYMENT_FAILED = "payment_failed"


class OrderCreate(BaseModel):
    """Маршрут заказа. Тариф рассчитывает сервер."""

    from_address: str = Field(min_length=1, max_length=256)
    to_address: str = Field(min_length=1, max_length=256)
    pickup_lat: float = Field(ge=-85.05112878, le=85.05112878)
    pickup_lon: float = Field(ge=-180, le=180)
    destination_lat: float | None = Field(default=None, ge=-90, le=90)
    destination_lon: float | None = Field(default=None, ge=-180, le=180)


class OrderDriveBegin(BaseModel):
    """Запрос смены статуса поездки (начало/переход между статусами заказа)."""
    trip: OrderStatus


class OrderResponceSchema(BaseModel):
    """Ответ по заказу для REST-эндпоинтов и payload outbox-событий.

    from_attributes=True позволяет собирать схему напрямую из OrderTaxiORM;
    model_dump(mode="json") кладётся в Kafka/RabbitMQ-конверты.
    """
    id: int
    from_address: str
    to_address: str
    price: Decimal
    driver_id: int | None = None
    created_at: datetime
    user_id: int
    status: OrderStatus
    pickup_lat: float | None = None
    pickup_lon: float | None = None
    destination_lat: float | None = None
    destination_lon: float | None = None
    model_config = ConfigDict(
                from_attributes=True,
                populate_by_name=True)
