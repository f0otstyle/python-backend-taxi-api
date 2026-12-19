from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from client import Paymentclient
from config import settings
from repositories import OrderTaxiRepository
from schemas import OrderCreate, OrderResponceSchema, OrderStatus


class OrderTaxiService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.order_taxi_repo = OrderTaxiRepository(db)
        self.client = Paymentclient(base_url=settings.PAYMENT_SERVICE_URL)

    async def create_order_taxi(
        self,
        user_id: int,
        idempotency_key: str,
        access_token: str,
        order_taxi_create: OrderCreate,
    ) -> OrderResponceSchema:
        repo = self.order_taxi_repo
        existing = await repo.get_idempotency_key(idempotency_key)
        if existing is not None:
            return self._response_for_retry(existing, user_id, order_taxi_create)
        # Release the DB connection before calling the payment API.
        await self.db.rollback()

        price = settings.FLAT_TRIP_PRICE
        balance = await self.client.get_balance(access_token=access_token)
        if balance is None or balance < price:
            raise HTTPException(409, "Недостаточно средств на балансе")

        try:
            async with self.db.begin():
                order = await repo.create_order(
                    user_id=user_id,
                    idempotency_key=idempotency_key,
                    price=price,
                    **order_taxi_create.model_dump(),
                )
                response = OrderResponceSchema.model_validate(order)
                await repo.outbox(event_data={
                    "broker": "kafka",
                    "event_id": str(uuid4()),
                    "event_type": "offer.events",
                    "payload": response.model_dump(mode="json"),
                })
        except IntegrityError:
            existing = await repo.get_idempotency_key(idempotency_key)
            if existing is None:
                raise
            return self._response_for_retry(existing, user_id, order_taxi_create)
        return response

    def _response_for_retry(
        self, existing, user_id: int, route: OrderCreate
    ) -> OrderResponceSchema:
        if existing.user_id != user_id:
            raise HTTPException(409, "Ключ уже занят другим запросом")
        if any(getattr(existing, field) != value for field, value in route.model_dump().items()):
            raise HTTPException(409, "Ключ уже использован для другого маршрута")
        return OrderResponceSchema.model_validate(existing)

    async def delete_id_orders(self, order_id: int, user_id: int) -> None:
        repo = self.order_taxi_repo
        async with self.db.begin():
            order = await repo.cancel_unassigned_order(order_id, user_id)
            if order is None:
                existing = await repo.get_owned_order(order_id, user_id)
                if existing is None:
                    raise HTTPException(404, "Заказ не найден")
                if existing.status != OrderStatus.CANCELLED.value:
                    raise HTTPException(409, "Этот заказ можно отменить через ride-service")
                return

            await repo.outbox(event_data={
                "broker": "kafka",
                "event_id": str(uuid4()),
                "event_type": "order.cancelled",
                "payload": {"order_id": order_id},
            })

    async def list_order(self, user_id: int) -> list[OrderResponceSchema]:
        rows = await self.order_taxi_repo.list_order(user_id)
        return [OrderResponceSchema.model_validate(row) for row in rows]

    async def history_get(self, user_id: int) -> list[OrderResponceSchema]:
        rows = await self.order_taxi_repo.get_history(user_id)
        return [OrderResponceSchema.model_validate(row) for row in rows]

    async def get_order_id(self, order_id: int, user_id: int) -> OrderResponceSchema:
        order = await self.order_taxi_repo.get_owned_order(order_id, user_id)
        if order is None:
            raise HTTPException(404, "Заказ не найден")
        return OrderResponceSchema.model_validate(order)
