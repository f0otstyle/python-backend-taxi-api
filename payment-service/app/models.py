from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB

from base import Base, money_money
from sqlalchemy.orm import mapped_column, Mapped


class PaymentORM(Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("order_id", name="uq_payments_order"),
        CheckConstraint(
            "amount > 0 AND amount < 100000000",
            name="ck_payments_positive_amount",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(nullable=False)
    user_id: Mapped[int] = mapped_column(nullable=False)
    driver_id: Mapped[int] = mapped_column(nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="completed")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PaymentClientORM(Base):
    __tablename__ = "balance_client"
    __table_args__ = (
        CheckConstraint(
            "balance >= 0 AND balance < 100000000",
            name="ck_client_balance_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
                                         unique=True
                                         )
    balance: Mapped[money_money] = mapped_column(nullable=False,
                                                 default=0
                                                 )


class PaymentDriverORM(Base):
    __tablename__ = "balance_driver"
    __table_args__ = (
        CheckConstraint(
            "balance >= 0 AND balance < 100000000",
            name="ck_driver_balance_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    driver_id: Mapped[int] = mapped_column(
                                         unique=True
                                         )
    balance: Mapped[money_money] = mapped_column(nullable=False,
                                                 default=0
                                                 )


class ProccesEvent(Base):
    __tablename__ = 'procces_event'

    event_id: Mapped[str] = mapped_column(primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now()
    )


class Outbox(Base):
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
