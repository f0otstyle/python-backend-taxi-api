from decimal import Decimal

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError

# один httpx-клиент на процесс, а не на каждый запрос:
# иначе под нагрузкой течём по соединениям
_shared_client: httpx.AsyncClient | None = None


def get_shared_client() -> httpx.AsyncClient:
    """Возвращает единственный на процесс httpx-клиент (lazy singleton).

    Переиспользует пул соединений между запросами, чтобы под нагрузкой
    не плодить новые подключения к соседним сервисам.
    """
    global _shared_client
    if _shared_client is None:
        _shared_client = httpx.AsyncClient(timeout=5.0)
    return _shared_client


async def close_shared_client():
    global _shared_client
    if _shared_client is not None:
        await _shared_client.aclose()
        _shared_client = None


class BalanceResponse(BaseModel):
    balance: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class Paymentclient:
    """HTTP-клиент payment-service для синхронных проверок баланса пользователя.

    Вызывается сервисным слоем при создании заказа перед списанием средств.
    """

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = get_shared_client()

    async def get_balance(self, *, access_token: str) -> Decimal | None:
        """Запрашивает баланс пользователя у payment-service.

        Args:
            access_token: токен доступа для аутентификации.

        Отсутствие карты возвращается как None. Ошибка зависимости вызывает 503.
        """
        try:
            response = await self._client.get(
                f"{self.base_url}/pay/balance",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return BalanceResponse.model_validate_json(response.content).balance
        except (httpx.HTTPError, ValidationError) as exc:
            raise HTTPException(503, "Сервис платежей недоступен") from exc
