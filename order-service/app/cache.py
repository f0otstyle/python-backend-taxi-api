from random import randint
from time import time

from redis.asyncio import Redis
from config import settings
import json

ORDER_ENTITY = "order"


def order_cache_id(user_id: int, identifier: int | str) -> str:
    return f"user:{user_id}:{identifier}"


class RedisCachedBackend:
    """Кеш-бэкенд на Redis для order-service: хранение сериализованных заказов.

    Используется сервисным слоем (cache-aside) и для Redis-локов
    защиты от гонок создания заказа.
    """

    def __init__(self, cache_ttl_seconds: int | None):
        self.redis = Redis.from_url(
            settings.DATABASE_URL_redis,
            decode_responses=True
            )
        self.cache_ttl_seconds = cache_ttl_seconds
        self.prefix = 'taxi'

    def _make_key(self, entity: str, identifier: str) -> str:
        """Собирает полный ключ Redis в формате `taxi:<entity>:<identifier>`."""
        return f'{self.prefix}:{entity}:{identifier}'

    async def get(
                  self,
                  entity: str,
                  identifier: str
                  ) -> dict | list[dict] | None:
        """Читает значение из кеша по ключу сущности.

        Args:
            entity: тип сущности (например, "order").
            identifier: идентификатор записи ("list" или id заказа).

        Returns:
            Десериализованный JSON (dict или список dict) либо None, если ключа нет.
        """
        key = self._make_key(entity, identifier)
        data = await self.redis.get(key)
        if data:
            return json.loads(data)
        return None

    async def set(self,
                  entity: str,
                  identifier: str,
                  value: dict | list[dict]
                  ):
        """Кладёт значение в кеш с TTL бэкенда.

        Args:
            entity: тип сущности.
            identifier: идентификатор записи.
            value: сериализуемый в JSON payload (dict или список dict).
        """
        key = self._make_key(entity=entity, identifier=identifier)
        await self.redis.set(key, json.dumps(value), ex=self.cache_ttl_seconds)

    async def delete(self, entity: str, identifier: str):
        """Удаляет запись кеша (инвалидация после изменения заказа)."""
        key = self._make_key(entity=entity, identifier=identifier)
        await self.redis.delete(key)

    async def close(self):
        """Закрывает соединение с Redis при остановке сервиса."""
        await self.redis.close()


class Ratelimit:
    """Ограничитель частоты запросов (sliding window) на Redis zset.

    Ключ — пара (клиент, эндпоинт); старые записи окна вычищаются,
    счётчик и TTL обновляются атомарно через pipeline.
    """

    def __init__(self):
        self.redis = Redis.from_url(
                    settings.DATABASE_URL_redis,
                    decode_responses=True
                )
        self.prefix = 'rate_limite'

    def _make_key(self, entity: str, identifier: str | int) -> str:
        """Собирает ключ лимитера в формате `rate_limite:<endpoint>:<identifier>`."""
        return f'{self.prefix}:{entity}:{identifier}'

    async def is_limited(
            self,
            identifier: str | int,
            endpoint: str,
            max_request: int,
            window_seconds: int
    ):
        """Проверяет, исчерпал ли клиент лимит запросов на эндпоинте за окно.

        Args:
            identifier: идентификатор клиента (id или строка).
            endpoint: имя эндпоинта, для которого считается лимит.
            max_request: максимум запросов за окно.
            window_seconds: размер скользящего окна в секундах.

        Returns:
            True, если лимит превышен; иначе ничего не возвращает (None).
        """
        key = self._make_key(entity=endpoint, identifier=identifier)

        current_ms = time() * 1000

        window_start_ms = current_ms - window_seconds * 1000

        current_request = f"{time() * 1000}-{randint(0, 100_000)}"

        async with self.redis.pipeline() as pipe:
            await pipe.zremrangebyscore(key, 0, window_start_ms)

            await pipe.zcard(key)

            await pipe.zadd(key, {current_request: current_ms})

            await pipe.expire(key, window_seconds)

            res = await pipe.execute()

        _, current_count, _, _ = res
        if current_count >= max_request:
            return True
