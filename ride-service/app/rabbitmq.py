# RabbitMQ-обвязка (копия драйверского модуля с исправленным config-импортом).
# Нужна релею для ветки broker == 'rabbitmq'.
import json

import aio_pika
from aio_pika.abc import (AbstractChannel,
                          AbstractConnection,
                          AbstractExchange,
                          AbstractQueue
                          )
from config import settings


EXCHANGE_NAME = "order_exchange"
QUEUE_NAME = "payment_queue"
ROUTING_KEY = "payment.search"

DLX_EXCHANGE = "payment.dlx"
DLQ_QUEUE = "payment_dlq"
DLQ_ROUTING_KEY = "payment.dead_letter"

RETRY_QUEUE = "payment_retry_queue"
RETRY_ROUTING_KEY = "payment.retry"
RETRY_TTL_MS = 5000
MAX_RETRIES = 3


async def connect_rabbitmq():
    """Создаёт устойчивое (robust) подключение к RabbitMQ по AMQP-строке из настроек."""
    return await aio_pika.connect_robust(settings.DATABASE_URL_rabbitmq)


async def setup_channel(connect: AbstractConnection):
    """Открывает канал с publisher confirms, объявляет основной exchange и настраивает QoS.

    Args:
        connect: активное RabbitMQ-соединение.

    Returns:
        Кортеж (канал, exchange).
    """
    channel = await connect.channel(publisher_confirms=True, on_return_raises=True)
    exchange = await channel.declare_exchange(EXCHANGE_NAME, durable=True)
    await channel.set_qos(prefetch_count=50)

    return channel, exchange


async def declare_dlx_exchange(channel: AbstractChannel):
    """Объявляет durable dead-letter exchange.

    Args:
        channel: открытый канал RabbitMQ.

    Returns:
        AbstractExchange: объявленный DLX-exchange.
    """
    return await channel.declare_exchange(DLX_EXCHANGE, durable=True)


async def declare_order_queue(
        channel: AbstractChannel,
        exchange: AbstractExchange
         ):
    """Объявляет основную quorum-очередь payment_queue и привязывает её к exchange.

    Args:
        channel: открытый канал RabbitMQ.
        exchange: exchange для привязки очереди.

    Returns:
        AbstractQueue: объявленная и привязанная очередь.
    """
    queue: AbstractQueue = await channel.declare_queue(
        name=QUEUE_NAME,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-consumer-timeout": 3000
            }
        )
    await queue.bind(exchange=exchange, routing_key=ROUTING_KEY)
    return queue


async def declare_dlx_queue(
        channel: AbstractChannel,
        exchange: AbstractExchange
         ):
    """Объявляет dead-letter очередь и привязывает её к DLX-exchange.

    Args:
        channel: открытый канал RabbitMQ.
        exchange: DLX-exchange для привязки очереди.

    Returns:
        AbstractQueue: объявленная dead-letter очередь.
    """
    queue_dlx: AbstractQueue = await channel.declare_queue(
        name=DLQ_QUEUE,
        durable=True
    )
    await queue_dlx.bind(exchange=exchange, routing_key=DLQ_ROUTING_KEY)
    return queue_dlx


async def declare_retry_queue(
        channel: AbstractChannel,
         ):
    """Объявляет retry-очередь с TTL; по истечении TTL сообщение уходит в основную очередь.

    Args:
        channel: открытый канал RabbitMQ.

    Returns:
        AbstractQueue: объявленная retry-очередь.
    """
    queue = await channel.declare_queue(
        RETRY_QUEUE,
        durable=True,
        arguments={
            "x-message-ttl": RETRY_TTL_MS,
            "x-dead-letter-exchange": EXCHANGE_NAME,
            "x-dead-letter-routing-key": ROUTING_KEY,
        },
    )
    return queue


async def event_publish_json(
        exchange: AbstractExchange,
        routing_key: str,
        data: dict,
        event_id: str | None = None,
        ):
    """Публикует JSON-сообщение в exchange (persistent) с message_id для дедупликации.

    Args:
        exchange: целевой RabbitMQ-exchange.
        routing_key: ключ маршрутизации (обычно event_type).
        data: сериализуемый dict-конверт события.
        event_id: идентификатор события для message_id (опционально).

    Returns:
        Результат публикации (Confirmation).
    """
    message = aio_pika.Message(
        json.dumps(data, ensure_ascii=False).encode(),
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        message_id=event_id,
        )
    return await exchange.publish(
        message,
        routing_key=routing_key,
        mandatory=True,
        )
