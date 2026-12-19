from decimal import Decimal

from sqlalchemy.orm import DeclarativeBase
from typing import Annotated
from sqlalchemy import Numeric, String


str_256 = Annotated[str, String(256)]
money_money = Annotated[Decimal, Numeric(10, 2)]


class Base(DeclarativeBase):
    """Декларативная база SQLAlchemy для ORM-моделей order-service (order_db).

    От неё наследуются все таблицы сервиса (заказы, outbox) — единый
    metadata для create_all при старте приложения.
    """
    pass
