from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from repositories import PaymentRepository
from schemas import MoneySchema, PaymentCommand, PaymentResponceSchema


class PaymentService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.payment_rep = PaymentRepository(db=self.db)

    async def create_card(self, user_id: int) -> None:
        await self.payment_rep.create_card_user(user_id)
        await self.db.commit()

    async def top_up_balance(self, user_id: int, payment: MoneySchema) -> None:
        await self.payment_rep.update_balance(user_id=user_id, money=payment.money)
        await self.db.commit()

    async def balance_user(self, user_id: int) -> PaymentResponceSchema:
        user_balance = await self.payment_rep.get_balance_users(
            user_id=user_id
        )
        if user_balance is None:
            raise HTTPException(404, "Карта не найдена — пополните счёт")
        return PaymentResponceSchema.model_validate(user_balance)

    async def payment(self, payload: dict) -> None:
        command = PaymentCommand.model_validate(payload)
        await self.payment_rep.payment_trip(**command.model_dump())
