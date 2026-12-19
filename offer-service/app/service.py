import httpx
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from repositories import OfferRepository
from schemas import OfferResponceSchemas


class OfferService:
    """Сервисный слой над OfferRepository для HTTP-эндпоинтов offer-service."""
    def __init__(self, db: AsyncSession, order_client: httpx.AsyncClient):
        self.offer_repo = OfferRepository(db=db)
        self.order_client = order_client

    async def get_offers(self, order_id: int, access_token: str) -> list[OfferResponceSchemas]:
        try:
            response = await self.order_client.head(
                f"/taxi/{order_id}",
                headers={"Authorization": f"Bearer {access_token}"},
            )
        except httpx.RequestError as exc:
            raise HTTPException(503, "Сервис заказов недоступен") from exc

        if response.status_code == 401:
            raise HTTPException(401, "Недействительный токен", headers={"WWW-Authenticate": "Bearer"})
        if response.status_code in (403, 404):
            raise HTTPException(404, "Офферов для заказа не найдено")
        if response.status_code != 204:
            raise HTTPException(503, "Сервис заказов недоступен")

        offers = await self.offer_repo.get_offers_by_order_id(order_id)
        if not offers:
            raise HTTPException(404, "Офферов для заказа не найдено")
        return [OfferResponceSchemas.model_validate(offer) for offer in offers]
