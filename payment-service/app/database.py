from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import models
from base import Base
from config import settings
from schema_migration import migrate_database


engine = create_async_engine(settings.DATABASE_URL_asyncpg, hide_parameters=True, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def create_tables():
    await migrate_database(engine, Base.metadata, "payment")


async def get_session():
    async with AsyncSessionLocal() as session:
        yield session
