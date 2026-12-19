import json
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer


def create_kafka_producer(url_kafka):
    """Создаёт AIOKafkaProducer с JSON-сериализацией значения и строковым ключом.

    Args:
        url_kafka: адрес брокера в формате host:port.

    Returns:
        Незапущенный продюсер — старт/стоп на вызывающей стороне (релей).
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
        topic: имя топика (= event_type outbox-строки, например offer.accepted).
        key: ключ партиционирования либо None.
        event: конверт {"event_id", "event_type", "payload"}.
    """
    return await producer.send_and_wait(
        topic=topic,
        key=key,
        value=event
        )
