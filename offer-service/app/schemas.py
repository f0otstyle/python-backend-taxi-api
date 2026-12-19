from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field
from decimal import Decimal


class OfferStatus(str, Enum):
    """Статусы оффера: ожидание, принятие водителем, отказ, истечение срока."""
    PENDING = "pending"      # Ожидает решения водителя
    ACCEPTED = "accepted"    # Водитель принял заказ
    REJECTED = "rejected"    # Водитель отклонил
    EXPIRED = "expired"      # Истекло время ожидания
    CANCELLED = "cancelled"


class OrderForOffer(BaseModel):
    id: int = Field(gt=0)
    pickup_lat: float = Field(ge=-85.05112878, le=85.05112878)
    pickup_lon: float = Field(ge=-180, le=180)
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class OrderCancelled(BaseModel):
    order_id: int = Field(gt=0)


class OfferSchemas(BaseModel):
    """Pydantic-схема оффера для валидации входных данных."""
    id: int
    order_id: int
    driver_id: int | None = None
    status: OfferStatus
    created_at: datetime


class OfferResponceSchemas(BaseModel):
    """Схема ответа API с оффером; собирается из ORM-объектов (from_attributes)."""
    id: int
    order_id: int
    driver_id: int | None = None
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
