from decimal import Decimal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Setting(BaseSettings):
    """Настройки order-service из переменных окружения / .env.

    Собирает параметры Postgres, Redis, Kafka, RabbitMQ и адрес
    payment-service; строки подключения собираются свойствами ниже.
    """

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
    PAYMENT_SERVICE_URL: str = "http://payment-service:8081"
    JWT_SECRET_KEY: str = Field(min_length=32)
    JWT_ALGORITHM: str = "HS256"
    FLAT_TRIP_PRICE: Decimal = Field(
        default=Decimal("350.00"), gt=0, max_digits=10, decimal_places=2
    )

    @property
    def DATABASE_URL_asyncpg(self):
        """DSN Postgres для asyncpg-движка SQLAlchemy (database order_db)."""
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.POSTGRES_DB}"

    @property
    def DATABASE_URL_redis(self):
        """DSN Redis (db 0) для кеша заказов, локов и лимитера."""
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/0"

    # aiokafka ждёт "host:port" — схемы "kafka://" у него нет
    @property
    def DATABASE_URL_kafka(self):
        """Адрес брокера Kafka в формате host:port для aiokafka."""
        return f"{self.KAFKA_HOST}:{self.KAFKA_PORT}"

    @property
    def DATABASE_URL_rabbitmq(self):
        """DSN amqp:// с учёткой гостя для aio_pika.connect_robust."""
        return f"amqp://{self.GUEST_USER}:{self.GUEST_PASSWORD}@{self.RABBITMQ__HOST}:{self.RABBITMQ_PORT}/"

    model_config = SettingsConfigDict(env_file=".env")


settings = Setting()
