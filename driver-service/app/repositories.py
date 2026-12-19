from collections.abc import Sequence
from decimal import Decimal
from sqlalchemy import case, exists, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from models import ClosedOfferSearch, DriversORM, OfferRideORM, ProccesEvent, Outbox
from schemas import DriverStatus


class DriversRepository:
    """Репозиторий водителей, офферов, дедуп-событий и outbox поверх AsyncSession."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, driver_id: int):
        """Возвращает водителя по первичному ключу.

        Args:
            driver_id: Идентификатор водителя.

        Returns:
            DriversORM или None, если водитель не найден.
        """
        return await self.db.get(DriversORM, driver_id)

    async def get_online_by_id(self, driver_id: int):
        """Возвращает водителя, только если он в статусе 'online'.

        Args:
            driver_id: Идентификатор водителя.

        Returns:
            DriversORM или None, если водитель не найден или не online.
        """
        return await self.db.scalar(select(DriversORM).where(
            DriversORM.id == driver_id,
            DriversORM.status == DriverStatus.ONLINE,
        ))

    async def set_driver_status(self, driver_id: int, status: str):
        """Обновляет статус водителя без возврата записи.

        Args:
            driver_id: Идентификатор водителя.
            status: Новый статус (значение DriverStatus).
        """
        stmt = (update(DriversORM)
                .where(DriversORM.id == driver_id)
                .values(status=status)
                )
        await self.db.execute(stmt)

    async def create_driver(self, *, user_id: int, name: str, car: str) -> DriversORM | None:
        return await self.db.scalar(
            pg_insert(DriversORM)
            .values(auth_user_id=user_id, name=name, car=car)
            .on_conflict_do_nothing(index_elements=[DriversORM.auth_user_id])
            .returning(DriversORM)
        )

    async def get_driver(self):
        """Возвращает случайного водителя с блокировкой строки SKIP LOCKED.

        Returns:
            DriversORM или None, если водителей нет.
        """
        stmt = (select(DriversORM)
                .order_by(func.random())
                .limit(1)
                .with_for_update(skip_locked=True)
                )
        return await self.db.scalar(stmt)

    async def update_status_driver(self,
                                   driver_id: int,
                                   status: str,
                                   lat: float | None = None,
                                   lon: float | None = None
                                   ):
        """Обновляет статус водителя и, если переданы, координаты.

        Args:
            driver_id: Идентификатор водителя.
            status: Новый статус.
            lat: Новая широта (None — не менять).
            lon: Новая долгота (None — не менять).

        Returns:
            Обновлённый DriversORM или None, если водитель не найден.
        """
        # собираем values, чтобы не затирать lat/lon в NULL, когда они не переданы
        values: dict = {"status": status}
        if lat is not None:
            values["lat"] = lat
        if lon is not None:
            values["lon"] = lon
        stmt = (update(DriversORM)
                .where(DriversORM.id == driver_id)
                .values(**values)
                .returning(DriversORM)
                )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def update_location_driver(self,
                                     driver_id: int,
                                     lat: float,
                                     lon: float
                                     ):
        """Обновляет координаты водителя в БД.

        Args:
            driver_id: Идентификатор водителя.
            lat: Широта.
            lon: Долгота.

        Returns:
            Обновлённый DriversORM или None, если водитель не найден.
        """
        stmt = (
            update(DriversORM)
            .where(DriversORM.id == driver_id)
            .values(lat=lat, lon=lon)
            .returning(DriversORM)
            .execution_options(populate_existing=True)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def claim_driver(self, driver_id: int):
        """Переводит водителя online -> busy (CAS по статусу).

        Args:
            driver_id: Идентификатор водителя.

        Returns:
            Обновлённый DriversORM или None, если водитель не в статусе online.
        """
        stmt = (update(DriversORM)
                .where(DriversORM.id == driver_id,
                       DriversORM.status == DriverStatus.ONLINE)
                .values(status=DriverStatus.BUSY)
                .returning(DriversORM))
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def try_claim_event(self, event_id: str) -> bool:
        """Пытается атомарно занять событие для обработки (дедупликация).

        INSERT ... ON CONFLICT DO NOTHING: вставка удалась — событие ещё
        не обработано и захвачено этим воркером.

        Args:
            event_id: Идентификатор события-конверта.

        Returns:
            True, если событие захвачено впервые; False, если уже обработано.
        """
        # INSERT ... ON CONFLICT DO NOTHING + RETURNING:
        # вставилась -> событие наше; конфликт -> уже обработано (дедуп).
        # (rowcount у Result в mypy недоступен — смотрим RETURNING)
        stmt = pg_insert(ProccesEvent).values(
            event_id=event_id
        ).on_conflict_do_nothing().returning(ProccesEvent.event_id)
        claimed = await self.db.scalar(stmt)
        return claimed is not None

    async def create_pending_offer(self, driver_id: int, order_id: int, price: Decimal):
        statement = pg_insert(OfferRideORM).values(
            driver_id=driver_id,
            order_id=order_id,
            price=price,
            status="pending",
        )
        await self.db.execute(
            statement.on_conflict_do_nothing(
                index_elements=[OfferRideORM.order_id, OfferRideORM.driver_id]
            )
        )

    async def accept_offer(self, offer_id: int, driver_id: int):
        """Переводит свой pending-оффер в requested, пока водитель онлайн."""
        if await self.lock_driver_status(driver_id) != DriverStatus.ONLINE:
            return None
        return await self.db.scalar(
            update(OfferRideORM)
            .where(
                OfferRideORM.id == offer_id,
                OfferRideORM.driver_id == driver_id,
                OfferRideORM.status == "pending",
            )
            .values(status="requested")
            .returning(OfferRideORM)
        )

    async def lock_driver_status(self, driver_id: int) -> DriverStatus | None:
        return await self.db.scalar(
            select(DriversORM.status).where(DriversORM.id == driver_id).with_for_update()
        )

    async def has_offer_in_states(self, driver_id: int, states: tuple[str, ...]) -> bool:
        return bool(await self.db.scalar(select(exists().where(
            OfferRideORM.driver_id == driver_id,
            OfferRideORM.status.in_(states),
        ))))

    async def refresh_busy_status(self, driver_id: int):
        assigned = await self.has_offer_in_states(driver_id, ("assigned",))
        if assigned:
            await self.set_driver_status(driver_id, DriverStatus.BUSY.value)
        else:
            await self.db.execute(
                update(DriversORM)
                .where(DriversORM.id == driver_id, DriversORM.status == DriverStatus.BUSY)
                .values(status=DriverStatus.ONLINE)
            )

    async def get_offer(self, offer_id: int, driver_id: int):
        return await self.db.scalar(
            select(OfferRideORM).where(
                OfferRideORM.id == offer_id, OfferRideORM.driver_id == driver_id
            )
        )

    async def list_offers(self, driver_id: int):
        offers = await self.db.scalars(
            select(OfferRideORM)
            .where(OfferRideORM.driver_id == driver_id)
            .order_by(OfferRideORM.id.desc())
            .limit(50)
        )
        return offers.all()

    async def list_online_ids(self, candidate_ids: Sequence[int]) -> set[int]:
        ids = await self.db.scalars(
            select(DriversORM.id).where(
                DriversORM.id.in_(candidate_ids),
                DriversORM.status == DriverStatus.ONLINE,
                DriversORM.auth_user_id.is_not(None),
            )
        )
        return set(ids)

    async def lock_offer_search(self, order_id: int) -> None:
        # Поиск и его закрытие слушают разные топики, но меняют один заказ.
        await self.db.execute(select(func.pg_advisory_xact_lock(47002, order_id)))

    async def is_offer_search_closed(self, order_id: int) -> bool:
        return await self.db.get(ClosedOfferSearch, order_id) is not None

    async def close_offer_search(self, order_id: int) -> None:
        await self.db.execute(
            pg_insert(ClosedOfferSearch).values(order_id=order_id).on_conflict_do_nothing()
        )

    async def apply_offer_decision(
        self, order_id: int, driver_id: int, offer_id: int, decision: str
    ) -> None:
        await self.lock_driver_status(driver_id)
        await self.db.execute(
            update(OfferRideORM)
            .where(
                OfferRideORM.id == offer_id,
                OfferRideORM.order_id == order_id,
                OfferRideORM.driver_id == driver_id,
                OfferRideORM.status == "requested",
            )
            .values(status=decision)
        )
        if decision == "assigned":
            await self.close_offer_search(order_id)
            await self.db.execute(
                update(OfferRideORM)
                .where(
                    OfferRideORM.order_id == order_id,
                    OfferRideORM.id != offer_id,
                    OfferRideORM.status == "pending",
                )
                .values(status="rejected")
            )
            await self.refresh_busy_status(driver_id)

    async def finish_offer_search(
        self, order_id: int, outcome: str, driver_id: int | None,
    ) -> None:
        if driver_id is not None:
            await self.lock_driver_status(driver_id)
        await self.close_offer_search(order_id)
        if driver_id is None:
            winner = OfferRideORM.status == "assigned"
        else:
            winner = OfferRideORM.driver_id == driver_id
        await self.db.execute(
            update(OfferRideORM)
            .where(
                OfferRideORM.order_id == order_id,
                OfferRideORM.status.in_(("pending", "requested", "assigned")),
            )
            .values(status=case((winner, outcome), else_="rejected"))
        )
        if driver_id is not None:
            await self.refresh_busy_status(driver_id)

    async def outbox(self, event_data: dict):
        """Добавляет событие в outbox для последующей публикации релеем.

        Args:
            event_data: dict с ключами broker, event_id, event_type, payload.

        Returns:
            Outbox: Созданная outbox-строка.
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
        """Возвращает одно неопубликованное событие с блокировкой SKIP LOCKED.

        Returns:
            Sequence[Outbox]: Список неопубликованных outbox-строк.
        """
        result = await self.db.execute(select(Outbox).where(
                Outbox.published.is_(False)
            ).order_by(Outbox.id.asc()
                       ).limit(1).with_for_update(skip_locked=True))
        return result.scalars().all()

    async def mark_as_published(self, outbox_id: int):
        """Помечает outbox-строку как опубликованную.

        Args:
            outbox_id: Идентификатор строки outbox.
        """
        stmt = update(Outbox).where(Outbox.id == outbox_id).values(published=True)
        await self.db.execute(stmt)

    async def get_current_driver(self, user_id: int):
        """Возвращает водителя по user_id (sub из токена auth-service).

        Args:
            user_id: Идентификатор пользователя (sub из токена auth-service).

        Returns:
            DriversORM или None, если водитель не найден.
        """
        result = await self.db.execute(select(DriversORM).where(
                    DriversORM.auth_user_id == user_id
                ))
        return result.scalar_one_or_none()
