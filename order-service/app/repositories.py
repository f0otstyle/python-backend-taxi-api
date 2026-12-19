from decimal import Decimal

from sqlalchemy import and_, exists, func, select, update, insert

from sqlalchemy.ext.asyncio import AsyncSession
from models import OrderTaxiORM, Outbox, ProccesEvent
from sqlalchemy.dialects.postgresql import insert as pg_insert
from logging_log import logger


class OrderTaxiRepository:
    """Слой доступа к order_db: CRUD заказов, выборка истории и запись outbox.

    Не коммитит транзакции сам (только flush) — границу транзакции держит
    сервисный слой / роут; кроме outbox-методов, которые работают в ролее.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_all(self):
        """Возвращает все заказы без сортировки."""
        result = await self.db.execute(select(OrderTaxiORM))
        return result.scalars().all()

    async def get_by_id(self, order_id):
        """Возвращает заказ по PK или None, если его нет."""
        return await self.db.get(OrderTaxiORM, order_id)

    async def get_owned_order(self, order_id: int, user_id: int):
        """Возвращает заказ указанного пассажира по ID."""
        return await self.db.scalar(select(OrderTaxiORM).where(
            OrderTaxiORM.id == order_id,
            OrderTaxiORM.user_id == user_id,
        ))

    async def create_order(self,
                           user_id: int,
                           idempotency_key: str | None,
                           from_address: str,
                           to_address: str,
                           price: Decimal,
                           driver_id: int | None = None,
                           pickup_lat: float | None = None,
                           pickup_lon: float | None = None,
                           destination_lat: float | None = None,
                           destination_lon: float | None = None
                           ):
        """Создаёт заказ и сразу получает сгенерированные поля (id, created_at).

        Args:
            user_id: владелец заказа (из JWT).
            idempotency_key: ключ повторных запросов (может быть None).
            from_address: адрес подачи.
            to_address: адрес назначения.
            price: стоимость поездки.
            driver_id: назначенный водитель (опционально).
            pickup_lat: широта точки подачи (опционально).
            pickup_lon: долгота точки подачи (опционально).
            destination_lat: широта назначения (опционально).
            destination_lon: долгота назначения (опционально).

        Returns:
            OrderTaxiORM: новый заказ после flush/refresh (без commit).
        """
        new_order_taxi = OrderTaxiORM(
            user_id=user_id,
            from_address=from_address,
            idempotency_key=idempotency_key,
            to_address=to_address,
            price=price,
            driver_id=driver_id,
            pickup_lat=pickup_lat,
            pickup_lon=pickup_lon,
            destination_lat=destination_lat,
            destination_lon=destination_lon
                                      )
        self.db.add(new_order_taxi)
        await self.db.flush()
        await self.db.refresh(new_order_taxi)
        logger.info("Order created id=%s", new_order_taxi.id)
        return new_order_taxi

    async def list_order(self, user_id: int):
        """Возвращает заказы пассажира без сортировки."""
        result = await self.db.execute(select(OrderTaxiORM).where(
            OrderTaxiORM.user_id == user_id,
        ))
        return result.scalars().all()

    async def cancel_unassigned_order(self, order_id: int, user_id: int):
        return await self.db.scalar(
            update(OrderTaxiORM).where(
                OrderTaxiORM.id == order_id,
                OrderTaxiORM.user_id == user_id,
                OrderTaxiORM.status == "created",
            ).values(status="cancelled").returning(OrderTaxiORM)
        )

    async def assign_driver(self, order_id: int, driver_id: int):
        # All assignments for the same driver serialize in order_db.
        await self.db.execute(select(func.pg_advisory_xact_lock(47001, driver_id)))
        has_active_order = await self.db.scalar(
            select(exists().where(
                OrderTaxiORM.driver_id == driver_id,
                OrderTaxiORM.status.in_(("accepted", "in_progress")),
                OrderTaxiORM.id != order_id,
            ))
        )
        if has_active_order:
            return None
        return await self.update_order_status(
            order_id=order_id,
            new_status="accepted",
            expected_status="created",
            expected_driver_id=driver_id,
        )

    async def history_order_taxi(self):
        """Возвращает заказы, отсортированные по времени создания (новые выше)."""
        result = await self.db.execute(
            select(OrderTaxiORM)
            .order_by(OrderTaxiORM.created_at.desc())
            )
        return result.scalars().all()

    async def get_idempotency_key(self, idempotency_key):
        """Ищет заказ по уникальному ключу идемпотентности.

        Используется при создании заказа: по ключу распознаётся
        повторный запрос и гонка параллельных созданий.

        Returns:
            OrderTaxiORM | None: заказ с таким ключом либо None.
        """
        result = await self.db.execute(
            select(OrderTaxiORM)
            .where(OrderTaxiORM.idempotency_key == idempotency_key)
        )
        return result.scalar_one_or_none()

    async def get_duplicate(self, to_address: str, user_id: int):
        """Ищет последний заказ того же пользователя с тем же адресом назначения.

        Args:
            to_address: адрес назначения для сравнения.
            user_id: владелец заказов.

        Returns:
            Самый свежий дубликат либо None.
        """
        return await self.db.scalar(select(OrderTaxiORM).where(
                and_(
                    OrderTaxiORM.to_address == to_address,
                    OrderTaxiORM.user_id == user_id
                )
            ).order_by(OrderTaxiORM.created_at.desc()))

    async def get_history(self, user_id: int):
        """Возвращает историю заказов пассажира, новые заказы первыми."""
        result = await self.db.execute(
            select(OrderTaxiORM)
            .where(OrderTaxiORM.user_id == user_id)
            .order_by(OrderTaxiORM.created_at.desc())
            )
        return result.scalars().all()

    async def update_order_status(
            self,
            order_id: int,
            new_status: str,
            expected_status: str | tuple[str, ...],
            expected_driver_id: int | None = None
            ) -> OrderTaxiORM | None:
        """Переводит заказ в новый статус при совпадении ожидаемого статуса.

        Условный UPDATE с RETURNING — оптимистичная защита от гонок:
        если текущий статус не равен expected_status, заказ не трогается.

        Args:
            order_id: id заказа.
            new_status: целевой статус.
            expected_status: статус, который должен быть сейчас.
            expected_driver_id: водитель, записываемый в строку.

        Returns:
            Обновлённый OrderTaxiORM либо None, если условие не выполнилось.
        """
        statuses = (expected_status,) if isinstance(expected_status, str) else expected_status
        stmt = (update(OrderTaxiORM).where(
            and_(
                OrderTaxiORM.id == order_id,
                OrderTaxiORM.status.in_(statuses),
            )
        ))
        # driver_id пишем только если передан — иначе затрём водителя NULL-ом
        values: dict = {'status': new_status}
        if expected_driver_id is not None:
            values['driver_id'] = expected_driver_id
        stmt = stmt.values(**values).returning(OrderTaxiORM)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def outbox(self, event_data: dict):
        """Добавляет строку в outbox в текущей транзакции (commit на стороне сервиса).

        Args:
            event_data: dict с ключами broker, event_id, event_type, payload.

        Returns:
            Outbox: созданная строка (published=False) после flush.
        """
        stmt = (insert(Outbox).values(
            broker=event_data['broker'],
            event_id=event_data['event_id'],
            event_type=event_data['event_type'],
            published=False,
            payload=event_data['payload']
        ).returning(Outbox))
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def get_outbox(self):
        """Берёт одну неопубликованную outbox-строку (по возрастанию id).

        FOR UPDATE SKIP LOCKED: несколько экземпляров релея не забирают
        одни и те же строки; блокировка живёт до конца транзакции релея.
        """
        result = await self.db.execute(select(Outbox).where(
                Outbox.published == False  # noqa: E712
            ).order_by(Outbox.id.asc()
                       ).limit(1).with_for_update(skip_locked=True))
        return result.scalars().all()

    async def mark_as_published(self, outbox_id: int):
        """Помечает outbox-строку опубликованной (commit делает релей)."""
        stmt = update(Outbox).where(Outbox.id == outbox_id).values(published=True)
        await self.db.execute(stmt)

    async def try_claim_event(self, event_id: str):
        stmt = pg_insert(ProccesEvent).values(
            event_id=event_id
        ).on_conflict_do_nothing().returning(ProccesEvent.event_id)
        claimed = await self.db.scalar(stmt)
        return claimed is not None
