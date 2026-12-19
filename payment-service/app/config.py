from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Setting(BaseSettings):
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    DB_HOST: str
    DB_PORT: int
    REDIS_HOST: str
    REDIS_PORT: int
    KAFKA_HOST: str
    KAFKA_PORT: int
    GUEST_USER: str
    GUEST_PASSWORD: str
    RABBITMQ_PORT: int
    RABBITMQ__HOST: str
    JWT_SECRET_KEY: str = Field(min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ALLOW_TEST_TOPUP: bool = False
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15  # 15 минут

    @property
    def DATABASE_URL_asyncpg(self):
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.POSTGRES_DB}"

    @property
    def DATABASE_URL_redis(self):
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/0"

    @property
    def DATABASE_URL_kafka(self):
        # aiokafka ждёт "host:port" — схемы "kafka://" у него нет
        return f"{self.KAFKA_HOST}:{self.KAFKA_PORT}"

    @property
    def DATABASE_URL_rabbitmq(self):
        return f"amqp://{self.GUEST_USER}:{self.GUEST_PASSWORD}@{self.RABBITMQ__HOST}:{self.RABBITMQ_PORT}/"


    model_config = SettingsConfigDict(env_file=".env")


settings = Setting()
