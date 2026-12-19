from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class RideStartCommand(BaseModel):
    order_id: int = Field(gt=0)
    driver_id: int = Field(gt=0)
    user_id: int = Field(gt=0)
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class RideStatus(str, Enum):
    """Статусы жизненного цикла поездки: created → in_progress → completed/cancelled."""
    CREATED = "created"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class RideResponseSchema(BaseModel):
    """Pydantic-схема поездки для ответов API (собирается из RideORM через from_attributes)."""
    id: int
    order_id: int
    driver_id: int
    user_id: int
    price: Decimal
    status: RideStatus
    started_at: datetime | None = None
    finished_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
