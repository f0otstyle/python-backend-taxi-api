from datetime import datetime
from sqlalchemy import TIMESTAMP, DateTime, Index, Numeric, String, func, text
from sqlalchemy.dialects.postgresql import JSONB

from base import Base, str_256, money_money
from sqlalchemy.orm import mapped_column, Mapped


class OrderTaxiORM(Base):
    """ORM-модель заказа такси в order_db (таблица order_taxi).

    Содержит маршрут, цену, статусы жизненного цикла и idempotency_key —
    уникальный ключ повторных запросов на создание заказа. user_id —
    просто ссылка на пользователя из auth-service (FK между сервисами нет).
    """
    __tablename__ = "order_taxi"
    __table_args__ = (
        Index(
            "uq_order_active_driver", "driver_id", unique=True,
            postgresql_where=text(
                "driver_id IS NOT NULL AND status IN ('accepted', 'in_progress')"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str_256] = mapped_column(nullable=False,
                                                     unique=True)
    from_address: Mapped[str_256]
    to_address: Mapped[str_256] = mapped_column(nullable=False)
    price: Mapped[money_money] = mapped_column(Numeric(10, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP,
                                                 server_default=func.now())
    driver_id: Mapped[int] = mapped_column(nullable=True)
    # users живёт в БД auth-service — FK между сервисами не делаем, только id
    user_id: Mapped[int] = mapped_column(nullable=False)

    pickup_lat: Mapped[float | None] = mapped_column(nullable=True)
    pickup_lon: Mapped[float | None] = mapped_column(nullable=True)

    destination_lat: Mapped[float | None] = mapped_column(nullable=True)
    destination_lon: Mapped[float | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        default="created",
        server_default="created"
    )


class Outbox(Base):
    """ORM-модель строки outbox в order_db (таблица outbox).

    Хранит события, которые репозиторий пишет в одной транзакции с
    изменением заказа, а outbox-релей публикует в выбранный брокер
    (kafka/rabbitmq) и помечает published=True.
    """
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


class ProccesEvent(Base):
    __tablename__ = 'procces_event'

    event_id: Mapped[str] = mapped_column(primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )
