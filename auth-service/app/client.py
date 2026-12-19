import httpx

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


class Paymentclient:

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = get_shared_client()

    async def create_card_users(self, user_id: int) -> dict:

        response = await self._client.get(
            f"{self.base_url}/pay/create_card/{user_id}",
        )
        response.raise_for_status()
        return response.json()
