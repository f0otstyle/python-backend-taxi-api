from datetime import datetime
from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB

from schemas import OfferStatus

from base import Base
from sqlalchemy.orm import mapped_column, Mapped


class OfferRideORM(Base):
    """Оффер на заказ: связь заказа с водителем и статусом ответа."""
    __tablename__ = "offer_ride_order"

    id: Mapped[int] = mapped_column(primary_key=True)
    # order_taxi живёт в БД order-service, drivers — в БД driver-service:
    # FK между сервисами не делаем, только id
    order_id: Mapped[int] = mapped_column(nullable=False)
    driver_id: Mapped[int | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        default=OfferStatus.PENDING.value
        )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )


class CancelledOrder(Base):
    """Запоминает отмену, даже если заказ ещё не дошёл до offer-service."""
    __tablename__ = "cancelled_orders"

    order_id: Mapped[int] = mapped_column(primary_key=True)


class ProccesEvent(Base):
    """Дедупликационная таблица: event_id уже обработанных событий."""
    __tablename__ = 'procces_event'

    event_id: Mapped[str] = mapped_column(primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )


class Outbox(Base):
    """Строка outbox: событие-конверт, ожидающее публикации в брокер."""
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
