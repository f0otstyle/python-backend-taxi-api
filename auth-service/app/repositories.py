from sqlalchemy import select, and_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from models import AuthORM
from security import hash_password


class AuthRepository:
    """Репозиторий auth-сервиса: работа с AuthORM через переданную сессию."""
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_username_and_email(self, username: str, email: str):
        """Возвращает пользователя по имени или None, если не найден."""
        return await self.db.scalar(
            select(AuthORM).where(and_(
                AuthORM.name == username,
                AuthORM.email == email
                ))
            )

    async def register(self, username: str, email: str, password: str):
        password_hash = await run_in_threadpool(hash_password, password)
        statement = insert(AuthORM).values(
            name=username,
            email=email,
            hash_password=password_hash,
            )
        return await self.db.scalar(
            statement.on_conflict_do_nothing(index_elements=[AuthORM.email])
            .returning(AuthORM)
        )
