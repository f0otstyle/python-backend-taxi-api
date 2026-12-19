from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_session
from schemas import MoneySchema, PaymentResponceSchema
from security import get_current_user_id
from service import PaymentService

router = APIRouter(prefix="/pay", tags=["Payments"])


def require_own_user_id(
    user_id: int = Path(gt=0),
    current_user_id: int = Depends(get_current_user_id),
) -> None:
    if user_id != current_user_id:
        raise HTTPException(403, "Карта принадлежит другому пользователю")


@router.post(
    "/create_card/{user_id}", status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_own_user_id)], deprecated=True,
)
@router.post("/create_card", status_code=status.HTTP_201_CREATED)
async def create_card(
    account_user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    await PaymentService(db=session).create_card(account_user_id)
    return {"message": "Карта пользователя создана"}


@router.post("/top-up/{user_id}", dependencies=[Depends(require_own_user_id)], deprecated=True)
@router.post("/top-up")
async def top_up_your_card(
    payload: MoneySchema,
    account_user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    if not settings.ALLOW_TEST_TOPUP:
        raise HTTPException(404, "Тестовое пополнение недоступно")
    await PaymentService(db=session).top_up_balance(user_id=account_user_id, payment=payload)
    return {"message": "Баланс пополнен"}


@router.get(
    "/balance/{user_id}", response_model=PaymentResponceSchema,
    dependencies=[Depends(require_own_user_id)], deprecated=True,
)
@router.get("/balance", response_model=PaymentResponceSchema)
async def get_balance(
    account_user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    return await PaymentService(db=session).balance_user(account_user_id)
