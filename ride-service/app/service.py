from uuid import uuid4

from sqlalchemy import func

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from logging_log import logger
from repositories import RideRepository
from schemas import RideResponseSchema, RideStartCommand, RideStatus


class RideService:
    """Сервисный слой ride-сервиса: жизненный цикл поездки и запись outbox-событий."""
    def __init__(self, db: AsyncSession):
        self.db = db
        self.ride_repo = RideRepository(db=self.db)

    async def create_ride_from_command(
            self, command: RideStartCommand) -> RideResponseSchema:
        """Создаёт поездку внутри транзакции обработчика RabbitMQ."""
        ride = await self.ride_repo.create_ride(**command.model_dump())
        return RideResponseSchema.model_validate(ride)

    async def get_ride(self, order_id: int, user_id: int) -> RideResponseSchema:
        return RideResponseSchema.model_validate(
            await self._get_own_ride(order_id, user_id)
        )

    async def start_trip(
            self,
            order_id: int,
            user_id: int) -> RideResponseSchema:
        """Начинает поездку: переводит её из created в in_progress и ставит started_at.

        Args:
            order_id: идентификатор заказа.
            user_id: идентификатор пассажира (проверка владельца).

        Returns:
            RideResponseSchema: обновлённая поездка.

        Raises:
            HTTPException: 404/403 — поездка не найдена или чужая; 409 — недопустимый переход статуса.
        """
        ride = await self._get_own_ride(order_id, user_id)

        updated = await self.ride_repo.update_status(
            ride_id=ride.id,
            new_status=RideStatus.IN_PROGRESS.value,
            expected_statuses=[RideStatus.CREATED.value],
            extra_values={"started_at": func.now()},
            )
        if not updated:
            raise HTTPException(
                409,
                f"Поездку нельзя начать: она в статусе '{ride.status}'"
                )

        await self.db.commit()
        logger.info(f"Поездка {ride.id} началась (заказ {order_id})")
        return RideResponseSchema.model_validate(updated)

    async def cancel_trip(
            self,
            order_id: int,
            user_id: int) -> RideResponseSchema:
        """Отменяет поездку (created/in_progress → cancelled) и кладёт событие ride.cancelled в outbox.

        Args:
            order_id: идентификатор заказа.
            user_id: идентификатор пассажира (проверка владельца).

        Returns:
            RideResponseSchema: отменённая поездка.

        Raises:
            HTTPException: 404/403 — поездка не найдена или чужая; 409 — недопустимый переход статуса.
        """
        ride = await self._get_own_ride(order_id, user_id)

        updated = await self.ride_repo.update_status(
            ride_id=ride.id,
            new_status=RideStatus.CANCELLED.value,
            expected_statuses=[RideStatus.CREATED.value,
                               RideStatus.IN_PROGRESS.value],
            )
        if not updated:
            raise HTTPException(
                409,
                f"Поездку нельзя отменить: она в статусе '{ride.status}'"
                )

        # order-service узнаёт об отмене событием и сам переведёт заказ
        await self.ride_repo.outbox(event_data={
            "broker": "kafka",
            "event_id": str(uuid4()),
            "event_type": "ride.cancelled",
            "payload": {
                "order_id": ride.order_id,
                "ride_id": ride.id,
                "user_id": ride.user_id,
                "driver_id": ride.driver_id,
            },
        })

        await self.db.commit()
        logger.info(f"Поездка {ride.id} отменена (заказ {order_id})")
        return RideResponseSchema.model_validate(updated)

    async def finish_ride(
            self,
            order_id: int,
            user_id: int) -> RideResponseSchema:
        """Завершает поездку (in_progress → completed), ставит finished_at и кладёт
        событие о завершении (для payment-service) в outbox.

        Args:
            order_id: идентификатор заказа.
            user_id: идентификатор пассажира (проверка владельца).

        Returns:
            RideResponseSchema: завершённая поездка.

        Raises:
            HTTPException: 404/403 — поездка не найдена или чужая; 409 — недопустимый переход статуса.
        """
        ride = await self._get_own_ride(order_id, user_id)

        updated = await self.ride_repo.update_status(
            ride_id=ride.id,
            new_status=RideStatus.COMPLETED.value,
            expected_statuses=[RideStatus.IN_PROGRESS.value],
            extra_values={"finished_at": func.now()},
            )
        if not updated:
            raise HTTPException(
                409,
                f"Поездку нельзя завершить: она в статусе '{ride.status}'"
                )

        payload = {
            "order_id": ride.order_id,
            "ride_id": ride.id,
            "user_id": ride.user_id,
            "driver_id": ride.driver_id,
        }
        await self.ride_repo.outbox(event_data={
            "broker": "kafka",
            "event_id": str(uuid4()),
            "event_type": "payment.events",
            "payload": {**payload, "price": str(ride.price)},
        })
        await self.ride_repo.outbox(event_data={
            "broker": "kafka",
            "event_id": str(uuid4()),
            "event_type": "ride.finished",
            "payload": payload,
        })

        await self.db.commit()
        logger.info(f"Поездка {ride.id} завершена (заказ {order_id})")
        return RideResponseSchema.model_validate(updated)

    async def _get_own_ride(self, order_id: int, user_id: int):
        """Находит поездку по заказу и проверяет, что она принадлежит пользователю.

        Args:
            order_id: идентификатор заказа.
            user_id: идентификатор пассажира.

        Returns:
            RideORM: найденная поездка.

        Raises:
            HTTPException: 404, если поездка не найдена; 403, если она чужая.
        """
        ride = await self.ride_repo.get_by_order_id(order_id)
        if not ride:
            logger.info(f'Поездка для заказа {order_id} не найдена')
            raise HTTPException(404, "Поездка не найдена")
        if ride.user_id != user_id:
            raise HTTPException(403, "Это не ваша поездка")
        return ride
