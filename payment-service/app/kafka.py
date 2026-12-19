import json
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer


def create_kafka_producer(url_kafka):
    """Создаёт AIOKafkaProducer с JSON-сериализацией значения и строковым ключом.

    Args:
        url_kafka: адрес брокера в формате host:port.

    Returns:
        Незапущенный продюсер — старт (start/stop) на вызывающей стороне.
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
        topic: имя топика (для outbox — event_type, например "offer.events").
        key: ключ партиционирования (обычно user_id) либо None.
        event: конверт {"event_id", "event_type", "payload"}.

    Returns:
        Метаданные записи (TopicPartition, offset).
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
    """Создаёт AIOKafkaConsumer с чтением исходных байтов и ручным коммитом.

    Args:
        topics: список топиков для подписки.
        group_id: consumer group для балансировки партиций.
        bootstrap_servers: адрес брокера, по умолчанию localhost:9092.
        from_beginning: True — читать с earliest, False — с latest.

    Returns:
        Незапущенный консюмер; смещения коммитит вызывающая сторона.
    """
    return AIOKafkaConsumer(
        *topics,
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        auto_offset_reset='earliest' if from_beginning else 'latest',
        enable_auto_commit=False,
    )
