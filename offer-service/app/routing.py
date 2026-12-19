from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session
from service import OfferService
from schemas import OfferResponceSchemas

router = APIRouter(prefix="/offers", tags=["Offers"])
bearer = HTTPBearer(auto_error=False)


@router.get(
    '/{order_id}',
    status_code=status.HTTP_200_OK,
    response_model=list[OfferResponceSchemas]
    )
async def get_offers_by_order(
    request: Request,
    order_id: int = Path(gt=0, le=2_147_483_647),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
):
    """Записи поиска водителя для заказа текущего пассажира."""
    if credentials is None:
        raise HTTPException(401, "Требуется Bearer-токен", headers={"WWW-Authenticate": "Bearer"})
    service = OfferService(db=session, order_client=request.app.state.order_client)
    return await service.get_offers(order_id, credentials.credentials)
