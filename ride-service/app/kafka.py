import json
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer


def create_kafka_producer(url_kafka):
    """Создаёт AIOKafkaProducer с JSON-сериализацией значений (UTF-8).

    Args:
        url_kafka: адрес брокера в виде 'host:port'.

    Returns:
        AIOKafkaProducer: настроенный, но ещё не запущенный продюсер.
    """
    return AIOKafkaProducer(
        bootstrap_servers=url_kafka,
        acks="all",
        request_timeout_ms=5000,
        value_serializer=lambda v: json.dumps(
            v, ensure_ascii=False).encode("utf-8"),
        key_serializer=lambda k: k.encode("utf-8") if k else None,
    )


async def publish_kafka_event(
        producer: AIOKafkaProducer,
        topic: str,
        key: str,
        event: dict
        ):
    """Публикует событие в топик Kafka и ждёт подтверждения брокера.

    Args:
        producer: запущенный AIOKafkaProducer.
        topic: имя топика (в проекте — event_type).
        key: ключ партиционирования (обычно user_id) или None.
        event: конверт события {event_id, event_type, payload}.

    Returns:
        RecordMetadata: метаданные записи от брокера.
    """
    return await producer.send_and_wait(
        topic=topic,
        key=key,
        value=event
        )


def create_kafka_consumer(
        topics: list[str],
        group_id: str,
        bootstrap_servers='localhost:9092',
        from_beginning: bool = True
):
    """Создаёт AIOKafkaConsumer с JSON-десериализацией и отключённым авто-коммитом.

    Args:
        topics: список топиков для подписки.
        group_id: идентификатор consumer-группы.
        bootstrap_servers: адрес брокера 'host:port' (по умолчанию localhost:9092).
        from_beginning: True — читать с earliest, False — с latest.

    Returns:
        AIOKafkaConsumer: настроенный консьюмер.
    """
    return AIOKafkaConsumer(
        *topics,
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        auto_offset_reset='earliest' if from_beginning else 'latest',
        enable_auto_commit=False,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
