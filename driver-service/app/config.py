from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Setting(BaseSettings):
    """Настройки сервиса, загружаемые из переменных окружения / файла .env."""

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
    ALLOW_TEST_DRIVER_REGISTRATION: bool = False

    @property
    def DATABASE_URL_asyncpg(self):
        """Строка подключения к PostgreSQL для async-движка SQLAlchemy."""
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.POSTGRES_DB}"

    @property
    def DATABASE_URL_redis(self):
        """URL подключения к Redis (база 0) в формате redis://host:port/0."""
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/0"

    # aiokafka ждёт "host:port" — схемы "kafka://" у него нет
    @property
    def DATABASE_URL_kafka(self):
        """Адрес Kafka-брокера в виде 'host:port' (без схемы)."""
        return f"{self.KAFKA_HOST}:{self.KAFKA_PORT}"

    @property
    def DATABASE_URL_rabbitmq(self):
        """AMQP-URL подключения к RabbitMQ с учётными данными гостя."""
        return f"amqp://{self.GUEST_USER}:{self.GUEST_PASSWORD}@{self.RABBITMQ__HOST}:{self.RABBITMQ_PORT}/"

    model_config = SettingsConfigDict(env_file=".env")


settings = Setting()
