from fastapi import APIRouter, Depends, HTTPException, Response, status
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session
from rate_limit import get_rate_limiter, Ratelimit
from schemas import TokenResponse, UserRegistration, UserLogin
from security import get_current_user_id
from service import AuthService


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    '/registrate',
    status_code=status.HTTP_201_CREATED,
    response_model=TokenResponse
    )
async def registrate(
    users: UserRegistration,
    session: AsyncSession = Depends(get_session)
):
    """POST /auth/registrate: регистрирует нового пользователя (201) и возвращает его данные."""
    service = AuthService(db=session)

    return await service.register_user(
        payload=users
    )


@router.post(
    '/login',
    response_model=TokenResponse,
    )
async def login(
    user: UserLogin,
    session: AsyncSession = Depends(get_session),
    rate_limiter: Ratelimit = Depends(get_rate_limiter)
        ):

    try:
        is_limited = await rate_limiter.is_limited(
            identifier=str(user.email).casefold(),
            endpoint="login",
            max_request=5,
            window_seconds=60,
        )
    except RedisError as exc:
        raise HTTPException(503, "Авторизация временно недоступна") from exc
    if is_limited:
        raise HTTPException(429, "Слишком много попыток входа")

    service = AuthService(db=session)
    token_response = await service.user_login(
        payload=user
    )
    return token_response


@router.get('/users/me')
async def users_me(user_id: int = Depends(get_current_user_id)):
    return {"id": user_id}


@router.post('/logout', status_code=status.HTTP_204_NO_CONTENT)
async def logout(user_id: int = Depends(get_current_user_id)):
    """Клиент удаляет Bearer-токен из локального хранилища."""
    return Response(status_code=status.HTTP_204_NO_CONTENT)
