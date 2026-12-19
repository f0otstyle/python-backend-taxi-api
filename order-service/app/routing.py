from fastapi import APIRouter, Depends, Header, HTTPException, Path, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from logging_log import log
from database import get_session
from repositories import OrderTaxiRepository
from service import OrderTaxiService
from schemas import OrderCreate, OrderResponceSchema

from security import get_current_user_id, bearer
from fastapi.security import HTTPAuthorizationCredentials

router = APIRouter(prefix="/taxi", tags=["Taxi Orders"])


@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    response_model=OrderResponceSchema
)
async def create_taxi_order(
    order_data: OrderCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=256),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> OrderResponceSchema:
    """Создание заказа такси: POST /taxi.

    ID пассажира берётся из Bearer-токена. Ключ Idempotency-Key
    из заголовка гарантирует ровно один заказ на повторный запрос; перед
    созданием сервис проверяет баланс в payment-service и пишет событие
    в outbox для offer-service.
    """
    access_token = credentials.credentials
    service = OrderTaxiService(db=session)

    return await service.create_order_taxi(
        user_id=user_id,
        access_token=access_token,
        idempotency_key=idempotency_key,
        order_taxi_create=order_data
    )


@router.get('/history',
            status_code=status.HTTP_200_OK,
)
@log
async def history_order_taxi(
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    """История заказов текущего пассажира, новые заказы первыми."""
    service = OrderTaxiService(db=session)
    return await service.history_get(user_id=user_id)


@router.get(
    "/{order_id}",
    status_code=status.HTTP_200_OK,
)
async def order_order_order_id(
    order_id: int,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    """Возвращает заказ текущего пассажира по ID."""
    service = OrderTaxiService(db=session)
    return await service.get_order_id(order_id=order_id, user_id=user_id)


@router.head("/{order_id}", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False)
async def check_order_access(
    order_id: int = Path(gt=0, le=2_147_483_647),
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> Response:
    if await OrderTaxiRepository(session).get_owned_order(order_id, user_id) is None:
        raise HTTPException(404, "Заказ не найден")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_taxi_order(
    order_id: int,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Отменяет заказ текущего пассажира и записывает событие в outbox."""
    service = OrderTaxiService(db=session)
    await service.delete_id_orders(order_id=order_id, user_id=user_id)


@router.get('/',
            status_code=status.HTTP_200_OK,
            response_model=list[OrderResponceSchema]
            )
@log
async def list_of_orders(
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    """Список заказов текущего пассажира."""
    service = OrderTaxiService(db=session)
    return await service.list_order(user_id=user_id)

# start/cancel/finish переезжают в ride-service (план пользователя):
# оффер принят -> driver-service публикует offer.accepted -> order-service
# подтверждает заказ -> order-service шлёт команду в ride-service по RabbitMQ.
