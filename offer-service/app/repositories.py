from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from models import CancelledOrder, OfferRideORM, Outbox, ProccesEvent
from schemas import OfferStatus, OrderForOffer


class OfferRepository:
    """Работа с БД offer-service: офферы, дедупликация событий, outbox."""
    def __init__(self, db: AsyncSession):
        self.db = db

    async def try_claim_event(self, event_id: str) -> bool:
        """Пытается захватить событие для обработки (идемпотентный claim).

        Args:
            event_id: идентификатор события-конверта.

        Returns:
            True, если строка вставлена (событие наше); False, если уже обработано.
        """
        # INSERT ... ON CONFLICT DO NOTHING + RETURNING:
        # вставилась строка -> событие наше, обрабатываем;
        # конфликт -> уже обработано другим воркером, пропускаем.
        # (rowcount у Result в mypy недоступен — смотрим RETURNING)
        stmt = pg_insert(ProccesEvent).values(
            event_id=event_id
        ).on_conflict_do_nothing().returning(ProccesEvent.event_id)
        claimed = await self.db.scalar(stmt)
        return claimed is not None

    async def process_offer_event(self, order: OrderForOffer):
        """Создаёт оффер по заказу и кладёт в outbox событие offer.search для driver-service.

        Args:
            order: данные заказа для поиска водителей.
        """
        # Поиск и отмена приходят из разных топиков. Сериализуем их по заказу.
        await self._lock_order(order.id)
        if await self.db.get(CancelledOrder, order.id) is not None:
            return
        existing = await self.db.scalar(
            select(OfferRideORM.id).where(OfferRideORM.order_id == order.id).limit(1)
        )
        if existing is not None:
            return

        new_offer = OfferRideORM(
            order_id=order.id,
            driver_id=None,  # водителя выберет driver-service
            status=OfferStatus.PENDING.value,
        )
        self.db.add(new_offer)

        outbox_payload = {
            "order_id": order.id,
            "pickup_lat": order.pickup_lat,
            "pickup_lon": order.pickup_lon,
            "price": str(order.price),
        }
        new_outbox = Outbox(
            broker='kafka',  # driver-service слушает Kafka-топик offer.search
            event_id=str(uuid4()),
            event_type="offer.search",
            published=False,
            payload=outbox_payload
        )
        self.db.add(new_outbox)

    async def cancel_order_offers(self, order_id: int):
        await self._lock_order(order_id)
        await self.db.execute(
            pg_insert(CancelledOrder)
            .values(order_id=order_id)
            .on_conflict_do_nothing(index_elements=[CancelledOrder.order_id])
        )
        await self.db.execute(
            update(OfferRideORM)
            .where(OfferRideORM.order_id == order_id)
            .values(status=OfferStatus.CANCELLED.value)
        )

    async def _lock_order(self, order_id: int):
        await self.db.execute(select(func.pg_advisory_xact_lock(47020, order_id)))

    async def get_offers_by_order_id(self, order_id: int):
        """Возвращает все офферы по идентификатору заказа.

        Args:
            order_id: идентификатор заказа.

        Returns:
            Список ORM-объектов OfferRideORM (возможно пустой).
        """
        stmt = (select(OfferRideORM).where(OfferRideORM.order_id == order_id))
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_outbox(self):
        """Возвращает старейшую доступную строку outbox.

        Returns:
            Список ORM-объектов Outbox, упорядоченный по id, с FOR UPDATE SKIP LOCKED.
        """
        result = await self.db.execute(select(Outbox).where(
                Outbox.published.is_(False)
            ).order_by(Outbox.id.asc()
                       ).limit(1).with_for_update(skip_locked=True))
        return result.scalars().all()

    async def mark_as_published(self, outbox_id: int):
        """Помечает outbox-строку как опубликованную.

        Args:
            outbox_id: идентификатор строки Outbox.
        """
        stmt = update(Outbox).where(Outbox.id == outbox_id).values(published=True)
        await self.db.execute(stmt)
