import httpx

_shared_client: httpx.AsyncClient | None = None


def get_shared_client() -> httpx.AsyncClient:
    global _shared_client
    if _shared_client is None:
        _shared_client = httpx.AsyncClient(timeout=5.0)
    return _shared_client


class Paymentdriverclient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = get_shared_client()

    async def create_card_driver(self, driver_id: int) -> dict:

        response = await self._client.get(
            f"{self.base_url}/pay/driver_card/{driver_id}",
        )
        response.raise_for_status()
        return response.json()
