from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Setting(BaseSettings):
    """Настройки auth-сервиса: Postgres, Redis и общий секрет JWT (читаются из .env/окружения)."""
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    DB_HOST: str
    DB_PORT: int
    # нужен rate limiter'у (sliding window в Redis)
    REDIS_HOST: str
    REDIS_PORT: int
    # auth-service подписывает токены, order-service проверяет подпись тем же ключом.
    JWT_SECRET_KEY: str = Field(min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0)

    @property
    def DATABASE_URL_asyncpg(self):
        """Строка подключения к Postgres для asyncpg-драйвера SQLAlchemy."""
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.POSTGRES_DB}"

    @property
    def DATABASE_URL_redis(self):
        """Строка подключения к Redis (DB 0) для rate limiter'а."""
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/0"

    model_config = SettingsConfigDict(env_file=".env")


settings = Setting()
