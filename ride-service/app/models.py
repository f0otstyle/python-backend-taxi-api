from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB

from base import Base
from sqlalchemy.orm import mapped_column, Mapped


class RideORM(Base):
    """ORM-модель поездки (таблица rides): заказ, водитель, пассажир, цена и статус жизненного цикла."""
    __tablename__ = "rides"
    __table_args__ = (UniqueConstraint("order_id", name="uq_rides_order_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(nullable=False)
    driver_id: Mapped[int] = mapped_column(nullable=False)
    user_id: Mapped[int] = mapped_column(nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        default="created",
        server_default="created"
    )
    started_at: Mapped[datetime | None] = mapped_column(nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )


class ProccesEvent(Base):
    """ORM-модель обработанных команд (таблица procces_event): дедупликация по event_id."""
    __tablename__ = 'procces_event'

    event_id: Mapped[str] = mapped_column(primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )


class Outbox(Base):
    """ORM-модель outbox-строки (таблица outbox): событие, ожидающее публикации в брокер."""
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
