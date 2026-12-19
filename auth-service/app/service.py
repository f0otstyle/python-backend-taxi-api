from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from schemas import UserRegistration, TokenResponse, UserLogin, UserRead
from repositories import AuthRepository
from security import verify_password, create_access_token
from config import settings


class AuthService:
    """Сервисный слой auth-сервиса: регистрация и поиск пользователей поверх AuthRepository."""
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repositories = AuthRepository(db=self.db)

    async def register_user(self, payload: UserRegistration):
        created_user = await self.repositories.register(
            username=payload.username,
            email=payload.email,
            password=payload.password,
        )
        if created_user is None:
            await self.db.rollback()
            raise HTTPException(409, "Аккаунт с таким email уже существует")
        await self.db.commit()
        return self._token_response(created_user)

    async def user_login(self, payload: UserLogin):
        user = await self.repositories.get_by_username_and_email(
            username=payload.username,
            email=payload.email
            )
        if user is None or not await run_in_threadpool(
            verify_password, payload.password, user.hash_password
        ):
            raise HTTPException(401, "Неверные учетные данные")
        return self._token_response(user)

    @staticmethod
    def _token_response(user) -> TokenResponse:
        public_user = UserRead.model_validate(user)
        access_token = create_access_token(
            user_id=public_user.id,
            username=public_user.username,
            email=public_user.email,
        )
        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            expire=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=public_user,
        )
