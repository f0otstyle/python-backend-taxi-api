from pydantic_settings import BaseSettings, SettingsConfigDict


class Setting(BaseSettings):
    """Настройки сервиса из переменных окружения / .env (БД, Redis, Kafka, RabbitMQ)."""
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
    ORDER_SERVICE_URL: str = "http://order-service:8000"

    @property
    def DATABASE_URL_asyncpg(self):
        """Строка подключения к PostgreSQL через asyncpg-драйвер."""
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.POSTGRES_DB}"

    @property
    def DATABASE_URL_redis(self):
        """Строка подключения к Redis (БД 0)."""
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/0"

    @property
    def DATABASE_URL_kafka(self):
        """Адрес bootstrap-серверов Kafka в формате host:port."""
        return f"{self.KAFKA_HOST}:{self.KAFKA_PORT}"

    @property
    def DATABASE_URL_rabbitmq(self):
        """Строка AMQP-подключения к RabbitMQ с учётными данными гостя."""
        return f"amqp://{self.GUEST_USER}:{self.GUEST_PASSWORD}@{self.RABBITMQ__HOST}:{self.RABBITMQ_PORT}/"

    model_config = SettingsConfigDict(env_file=".env")


settings = Setting()
