import json
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer


def create_kafka_producer(url_kafka):
    """Создаёт AIOKafkaProducer с JSON-сериализацией значения и str-ключа.

    Args:
        url_kafka: адрес bootstrap-серверов (host:port).

    Returns:
        Настроенный, но ещё не запущенный продюсер.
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
    """Публикует событие-конверт в Kafka-топик и ждёт подтверждения брокера.

    Args:
        producer: запущенный AIOKafkaProducer.
        topic: имя топика.
        key: ключ партиционирования (или None).
        event: dict события-конверта.

    Returns:
        Metadata сообщения от брокера.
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
    """Создаёт AIOKafkaConsumer с ручным коммитом offset.

    Args:
        topics: список топиков для подписки.
        group_id: идентификатор consumer-группы.
        bootstrap_servers: адрес брокера (host:port).
        from_beginning: читать с начала топика (earliest) или только новое (latest).

    Returns:
        Настроенный, но ещё не запущенный консьюмер.
    """
    return AIOKafkaConsumer(
        *topics,
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        auto_offset_reset='earliest' if from_beginning else 'latest',
        enable_auto_commit=False,
    )
