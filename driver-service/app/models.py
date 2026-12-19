from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import mapped_column, Mapped
from sqlalchemy import DateTime, Numeric, Enum, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from schemas import DriverStatus
from base import Base


class DriversORM(Base):
    """Таблица 'drivers': водители, их статус, координаты, рейтинг и баланс."""
    __tablename__ = "drivers"
    __table_args__ = (
        UniqueConstraint("auth_user_id", name="uq_drivers_auth_user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(nullable=False)
    car: Mapped[str] = mapped_column(nullable=False)
    status: Mapped[DriverStatus] = mapped_column(
        Enum(DriverStatus, native_enum=False,
            values_callable=lambda e: [m.value for m in e]),
        default=DriverStatus.OFFLINE,
        server_default="offline"
        )
    auth_user_id: Mapped[int | None] = mapped_column(
        nullable=True
        )
    lat: Mapped[float | None] = mapped_column(nullable=True, default=None)
    lon: Mapped[float | None] = mapped_column(nullable=True, default=None)
    rating: Mapped[float] = mapped_column(nullable=False, default=5.0)


class OfferRideORM(Base):
    """Персональные офферы водителям: живут в БД driver-service.

    Водитель запрашивает назначение, а решение возвращает order-service.
    """
    __tablename__ = "offer_ride"
    __table_args__ = (
        UniqueConstraint("order_id", "driver_id", name="uq_driver_offer_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(nullable=False)
    driver_id: Mapped[int] = mapped_column(nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )


class ProccesEvent(Base):
    """Таблица 'procces_event': дедупликация обработанных Kafka-событий по event_id."""
    __tablename__ = 'procces_event'

    event_id: Mapped[str] = mapped_column(primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )


class ClosedOfferSearch(Base):
    """Закрытие поиска хранится и после обработки опоздавшего события."""

    __tablename__ = "closed_offer_search"

    order_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)


class Outbox(Base):
    """Таблица 'outbox': исходящие события, ожидающие публикации в брокер."""
    __tablename__ = "outbox"

    id: Mapped[int] = mapped_column(primary_key=True)
    broker: Mapped[str] = mapped_column(String(20))
    event_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        unique=True
        )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    published: Mapped[bool] = mapped_column(default=False)
    payload: Mapped[dict] = mapped_column(JSONB)
