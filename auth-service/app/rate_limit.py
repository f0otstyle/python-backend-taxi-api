# Rate limiter (sliding window на Redis zset) + FastAPI-зависимость.
from hashlib import sha256
from uuid import uuid4

from redis.asyncio import Redis

from config import settings

LOGIN_WINDOW = """
local timestamp = redis.call('TIME')
local now_ms = tonumber(timestamp[1]) * 1000 + math.floor(tonumber(timestamp[2]) / 1000)
local window_ms = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])

redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now_ms - window_ms)
if redis.call('ZCARD', KEYS[1]) >= limit then
    return 1
end

redis.call('ZADD', KEYS[1], now_ms, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window_ms)
return 0
"""


class Ratelimit:
    """Rate limiter на скользящем окне (sliding window) поверх Redis zset."""
    def __init__(self):
        self.redis = Redis.from_url(
            settings.DATABASE_URL_redis,
            decode_responses=True
        )
        self.prefix = 'rate_limit'

    def _make_key(self, entity: str, identifier: str | int) -> str:
        """Собирает Redis-ключ вида 'rate_limit:{endpoint}:{identifier}'.

        Args:
            entity: имя эндпоинта, к которому применяется лимит.
            identifier: идентификатор клиента (например, username).

        Returns:
            Строковый Redis-ключ.
        """
        identifier_hash = sha256(str(identifier).encode()).hexdigest()
        return f'{self.prefix}:{entity}:{identifier_hash}'

    async def is_limited(
            self,
            identifier: str | int,
            endpoint: str,
            max_request: int,
            window_seconds: int
    ) -> bool:
        """Проверяет, превышен ли лимит запросов для identifier в скользящем окне.

        Чистит просроченную часть окна и считает текущие запросы; если лимит
        не превышен — добавляет новый запрос в zset и продлевает TTL ключа.

        Args:
            identifier: идентификатор клиента (username или IP).
            endpoint: имя эндпоинта, к которому применяется лимит.
            max_request: максимальное число запросов в окне.
            window_seconds: длина окна в секундах.

        Returns:
            True, если лимит превышен (запрос надо отклонить), иначе False.
        """
        key = self._make_key(entity=endpoint, identifier=identifier)

        blocked = await self.redis.eval(
            LOGIN_WINDOW, 1, key, window_seconds * 1000, max_request, uuid4().hex
        )
        return bool(blocked)


# один инстанс на процесс — одно Redis-соединение
_rate_limiter = Ratelimit()


def get_rate_limiter() -> Ratelimit:
    """FastAPI-зависимость: возвращает единственный на процесс инстанс Ratelimit."""
    return _rate_limiter
