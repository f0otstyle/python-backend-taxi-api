from itertools import batched
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from models import DriversORM
from redis_geo import RedisGeo
from repositories import DriversRepository
from schemas import DriverCreate, DriverStatus, OfferSearch

geo_index = RedisGeo()
OFFER_LIMIT = 10


class DriverService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.drive_repo = DriversRepository(db)

    async def create_driver(self, user_id: int, payload: DriverCreate) -> DriversORM:
        async with self.db.begin():
            driver = await self.drive_repo.create_driver(
                user_id=user_id, name=payload.name, car=payload.car
            )
            if driver is None:
                raise HTTPException(409, "Профиль водителя уже существует")
        return driver

    async def update_status(
        self,
        driver_id: int,
        status: DriverStatus,
        lat: float | None = None,
        lon: float | None = None,
    ):
        current = await self.drive_repo.lock_driver_status(driver_id)
        if current is None:
            raise HTTPException(404, "Водитель не найден")
        if await self.drive_repo.has_offer_in_states(driver_id, ("requested", "assigned")):
            raise HTTPException(409, "Нельзя менять доступность при назначении или поездке")
        driver = await self.drive_repo.update_status_driver(
            driver_id, status, lat=lat, lon=lon
        )
        if driver is None:
            raise HTTPException(404, "Водитель не найден")
        await self._sync_geo(driver)
        await self.db.commit()
        return driver

    async def update_local(self, driver_id: int, lat: float, lon: float):
        driver = await self.drive_repo.update_location_driver(driver_id, lat, lon)
        if driver is None:
            raise HTTPException(404, "Водитель не найден")
        await self._sync_geo(driver)
        await self.db.commit()
        return driver

    @staticmethod
    async def _sync_geo(driver: DriversORM) -> None:
        if driver.status in (DriverStatus.ONLINE, DriverStatus.BUSY):
            if driver.lat is None or driver.lon is None:
                raise HTTPException(422, "Для статуса online нужны координаты водителя")
            await geo_index.add_geo_driver(driver.id, driver.lat, driver.lon)
        else:
            await geo_index.remove_driver(driver.id)

    async def handle_incoming_offer(self, search: OfferSearch) -> None:
        """Создаёт офферы только для незакрытых поисков и доступных водителей."""
        if await self.drive_repo.is_offer_search_closed(search.order_id):
            return

        candidates = await geo_index.get_geo_search(
            lat=search.pickup_lat, lon=search.pickup_lon, radius=3
        )
        offered = 0
        # Redis keeps positions for busy drivers too. Filter by availability before applying the limit.
        for batch in batched(candidates, 250):
            online = await self.drive_repo.list_online_ids(batch)
            for driver_id in batch:
                if driver_id not in online:
                    continue
                await self.drive_repo.create_pending_offer(
                    driver_id=driver_id, order_id=search.order_id, price=search.price
                )
                offered += 1
                if offered == OFFER_LIMIT:
                    return

    async def accept_offer(self, offer_id: int, driver_id: int) -> dict:
        offer = await self.drive_repo.accept_offer(offer_id=offer_id, driver_id=driver_id)
        if offer is None:
            offer = await self.drive_repo.get_offer(offer_id, driver_id)
            if offer is None:
                raise HTTPException(404, "Оффер не найден")
            if offer.status not in {"requested", "assigned"}:
                raise HTTPException(409, "Оффер закрыт или водитель офлайн")
        else:
            await self.drive_repo.outbox(event_data={
                "broker": "kafka",
                "event_id": str(uuid4()),
                "event_type": "offer.accepted",
                "payload": {
                    "offer_id": offer.id,
                    "order_id": offer.order_id,
                    "driver_id": offer.driver_id,
                },
            })
            await self.db.commit()

        return {
            "offer_id": offer.id,
            "order_id": offer.order_id,
            "driver_id": offer.driver_id,
            "status": offer.status,
        }
