from decimal import Decimal
from uuid import uuid4

from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from models import Outbox, PaymentClientORM, PaymentDriverORM, PaymentORM, ProccesEvent


class PaymentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def update_balance(self, user_id: int, money: Decimal) -> PaymentClientORM:
        deposit = pg_insert(PaymentClientORM).values(user_id=user_id, balance=money)
        result = await self.db.scalars(
            deposit.on_conflict_do_update(
                index_elements=[PaymentClientORM.user_id],
                set_={"balance": PaymentClientORM.balance + deposit.excluded.balance},
            ).returning(PaymentClientORM)
        )
        return result.one()

    async def get_balance_users(self, user_id: int) -> PaymentClientORM | None:
        return await self.db.scalar(
            select(PaymentClientORM).where(PaymentClientORM.user_id == user_id)
        )

    async def outbox(self, event_data: dict):
        stmt = (insert(Outbox).values(
                    broker=event_data['broker'],
                    event_id=event_data['event_id'],
                    event_type=event_data['event_type'],
                    published=False,
                    payload=event_data['payload']
                ).returning(Outbox))
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def mark_as_published(self, outbox_id: int):
        stmt = (
            update(Outbox).where(Outbox.id == outbox_id).values(published=True)
            )
        return await self.db.execute(stmt)

    async def get_outbox(self):
        result = await self.db.execute(
            select(Outbox)
            .where(Outbox.published.is_(False))
            .order_by(Outbox.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        return result.scalars().all()

    async def try_claim_event(self, event_id: str):
        stmt = pg_insert(ProccesEvent).values(
            event_id=event_id
        ).on_conflict_do_nothing().returning(ProccesEvent.event_id)
        claimed = await self.db.scalar(stmt)
        return claimed is not None

    async def create_card_user(self, user_id: int) -> None:
        await self.db.execute(
            pg_insert(PaymentClientORM)
            .values(user_id=user_id, balance=Decimal("0"))
            .on_conflict_do_nothing(index_elements=[PaymentClientORM.user_id])
        )

    async def payment_trip(
        self, order_id: int, user_id: int, driver_id: int, price: Decimal
    ) -> None:
        payment = await self.db.scalar(
            pg_insert(PaymentORM)
            .values(
                order_id=order_id,
                user_id=user_id,
                driver_id=driver_id,
                amount=price,
                status="processing",
            )
            .on_conflict_do_nothing(index_elements=[PaymentORM.order_id])
            .returning(PaymentORM)
        )
        if payment is None:
            return

        payer_id = await self.db.scalar(
            update(PaymentClientORM)
            .where(
                PaymentClientORM.user_id == user_id,
                PaymentClientORM.balance >= price,
            )
            .values(balance=PaymentClientORM.balance - price)
            .returning(PaymentClientORM.id)
        )
        payload = {
            "order_id": order_id,
            "user_id": user_id,
            "driver_id": driver_id,
            "amount": str(price),
        }
        if payer_id is None:
            payment.status = "failed"
            payload["reason"] = "insufficient_funds"
        else:
            payout = pg_insert(PaymentDriverORM).values(driver_id=driver_id, balance=price)
            await self.db.execute(
                payout.on_conflict_do_update(
                    index_elements=[PaymentDriverORM.driver_id],
                    set_={"balance": PaymentDriverORM.balance + payout.excluded.balance},
                )
            )
            payment.status = "completed"

        await self.outbox(event_data={
            "broker": "kafka",
            "event_id": str(uuid4()),
            "event_type": f"payment.{payment.status}",
            "payload": payload,
        })
