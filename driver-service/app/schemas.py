from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field
from enum import Enum
from typing import Annotated, Literal

Latitude = Annotated[float, Field(ge=-85.05112878, le=85.05112878)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
PositiveId = Annotated[int, Field(gt=0, le=2_147_483_647)]


class DriverStatus(str, Enum):
    """Статусы водителя: online, offline, busy."""
    ONLINE = "online"
    OFFLINE = "offline"
    BUSY = "busy"


class DriverCreate(BaseModel):
    """Схема создания водителя: имя и автомобиль."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=256)
    car: str = Field(min_length=1, max_length=256)


class DriverUpdate(BaseModel):
    """Схема обновления водителя: имя, автомобиль, статус и координаты."""
    name: str
    car: str
    status: DriverStatus | None = None
    lat: float | None = None
    lon: float | None = None


class DriverUpdateStatusSchema(BaseModel):
    """Схема обновления статуса водителя с опциональными координатами."""
    status: Literal[DriverStatus.ONLINE, DriverStatus.OFFLINE]
    lat: Latitude | None = None
    lon: Longitude | None = None


class DriverUpdateLocationSchema(BaseModel):
    """Схема обновления координат водителя."""
    lat: Latitude
    lon: Longitude


class DriverSchema(BaseModel):
    """Схема водителя без координат (ответ на создание)."""
    id: int
    name: str
    car: str
    status: DriverStatus
    rating: float
    model_config = ConfigDict(
            from_attributes=True,
            populate_by_name=True)


class DriverResponseSchema(BaseModel):
    """Схема водителя с координатами для ответов API."""
    id: int
    name: str
    car: str
    status: DriverStatus
    rating: float
    lat: float | None = None
    lon: float | None = None
    model_config = ConfigDict(
            from_attributes=True,
            populate_by_name=True)


class DriverResponse(BaseModel):
    """Схема водителя для ответа на получение по id."""
    id: int
    name: str
    car: str
    status: DriverStatus
    rating: float

    model_config = ConfigDict(
        from_attributes=True
    )


class DriverOfferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    price: Decimal
    status: str


class OfferSearch(BaseModel):
    order_id: PositiveId
    pickup_lat: Latitude
    pickup_lon: Longitude
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class OfferDecision(BaseModel):
    offer_id: PositiveId
    order_id: PositiveId
    driver_id: PositiveId
    decision: Literal["assigned", "rejected"]


class SearchClosed(BaseModel):
    order_id: PositiveId
    driver_id: PositiveId | None = None
