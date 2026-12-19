from decimal import Decimal

from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from logging_log import logger
from models import RideORM, ProccesEvent, Outbox


class RideRepository:
    """Репозиторий ride-сервиса: поездки, дедупликация событий и outbox через переданную сессию."""
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_order_id(self, order_id: int) -> RideORM | None:
        """Возвращает единственную поездку для заказа."""
        return await self.db.scalar(
            select(RideORM).where(RideORM.order_id == order_id)
        )

    async def create_ride(self,
                          order_id: int,
                          driver_id: int,
                          user_id: int,
                          price: Decimal,
                          ) -> RideORM:
        """Создаёт поездку или возвращает существующую для того же заказа.

        Args:
            order_id: идентификатор заказа.
            driver_id: идентификатор водителя.
            user_id: идентификатор пассажира.
            price: цена поездки.

        Returns:
            RideORM: созданная поездка.
        """
        stmt = (
            pg_insert(RideORM)
            .values(order_id=order_id, driver_id=driver_id, user_id=user_id, price=price)
            .on_conflict_do_nothing(index_elements=[RideORM.order_id])
            .returning(RideORM)
        )
        ride = await self.db.scalar(stmt)
        if ride is not None:
            logger.info("Создана поездка %s для заказа %s", ride.id, order_id)
            return ride

        result = await self.db.scalars(
            select(RideORM).where(RideORM.order_id == order_id)
        )
        return result.one()

    async def update_status(self,
                            ride_id: int,
                            new_status: str,
                            expected_statuses: list[str],
                            extra_values: dict | None = None,
                            ) -> RideORM | None:
        """Переводит поездку в новый статус, если текущий входит в ожидаемые (атомарный UPDATE...RETURNING).

        Args:
            ride_id: идентификатор поездки.
            new_status: целевой статус.
            expected_statuses: статусы, из которых разрешён переход.
            extra_values: дополнительные колонки (например, started_at/finished_at).

        Returns:
            RideORM | None: обновлённая поездка или None, если переход невозможен.
        """
        values: dict = {"status": new_status}
        if extra_values:
            values.update(extra_values)
        stmt = (update(RideORM)
                .where(RideORM.id == ride_id,
                       RideORM.status.in_(expected_statuses))
                .values(**values)
                .returning(RideORM))
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def try_claim_event(self, event_id: str) -> bool:
        """Идемпотентно «занимает» событие вставкой event_id (ON CONFLICT DO NOTHING).

        Args:
            event_id: идентификатор события.

        Returns:
            bool: True, если событие занято впервые (надо обработать), False — уже обработано.
        """
        stmt = pg_insert(ProccesEvent).values(
            event_id=event_id
        ).on_conflict_do_nothing().returning(ProccesEvent.event_id)
        claimed = await self.db.scalar(stmt)
        return claimed is not None

    async def outbox(self, event_data: dict):
        """Добавляет строку в outbox (published=False) и возвращает её.

        Args:
            event_data: dict с ключами broker, event_id, event_type, payload.

        Returns:
            Outbox: созданная outbox-строка.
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
        """Забирает старейшую доступную строку outbox (FOR UPDATE SKIP LOCKED).

        Returns:
            Список неопубликованных событий (ORM-объекты Outbox).
        """
        result = await self.db.execute(select(Outbox).where(
                Outbox.published.is_(False)
            ).order_by(Outbox.id.asc()
                       ).limit(1).with_for_update(skip_locked=True))
        return result.scalars().all()

    async def mark_as_published(self, outbox_id: int):
        """Помечает outbox-строку как опубликованную (published=True), без commit.

        Args:
            outbox_id: идентификатор outbox-строки.
        """
        stmt = update(Outbox).where(Outbox.id == outbox_id).values(published=True)
        await self.db.execute(stmt)
