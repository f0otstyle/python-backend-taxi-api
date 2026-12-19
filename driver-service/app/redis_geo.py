from redis.asyncio import Redis
from config import settings


class RedisGeo:
    """Гео-индекс водителей в Redis GEO: добавление, удаление и поиск рядом."""

    def __init__(self):
        self.redis = Redis.from_url(
            settings.DATABASE_URL_redis,
            decode_responses=True
        )
        self.key = "taxi:drivers:geo"

    async def add_geo_driver(self, driver_id: int, lat: float, lon: float):
        """Добавляет/обновляет координаты водителя в гео-индексе Redis.

        Args:
            driver_id: Идентификатор водителя.
            lat: Широта.
            lon: Долгота.

        Returns:
            Число добавленных элементов (1 при вставке, 0 при обновлении).
        """
        return await self.redis.geoadd(
            self.key,
            (lon, lat, f"drivers:{driver_id}")
            )

    async def remove_driver(self, driver_id: int):
        """Удаляет водителя из гео-индекса.

        Args:
            driver_id: Идентификатор водителя.

        Returns:
            Число удалённых элементов (1 если был, 0 если нет).
        """
        return await self.redis.zrem(self.key, f"drivers:{driver_id}")

    async def get_geo_search(self, lat: float, lon: float, radius: float):
        """Ищет кандидатов в радиусе от точки, сортировка по расстоянию.

        Args:
            lat: Широта точки поиска.
            lon: Долгота точки поиска.
            radius: Радиус поиска в км.

        Returns:
            Список id водителей (int), отсортированный по удалённости.
        """
        results = await self.redis.geosearch(
            name=self.key,
            longitude=lon,
            latitude=lat,
            radius=radius,
            unit="km",
            sort="ASC"
        )
        return [int(r.split(":")[1]) for r in results]
