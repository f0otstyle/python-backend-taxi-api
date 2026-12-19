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
QUEUE_NAME = "offer_queue"
ROUTING_KEY = "offer.search"

DLX_EXCHANGE = "offer.dlx"
DLQ_QUEUE = "offer_dlq"
DLQ_ROUTING_KEY = "offer.dead_letter"

RETRY_QUEUE = "offer_retry_queue"
RETRY_ROUTING_KEY = "offer.retry"
RETRY_TTL_MS = 5000
MAX_RETRIES = 3


async def connect_rabbitmq():
    """Создаёт устойчивое (robust) соединение с RabbitMQ из настроек."""
    return await aio_pika.connect_robust(settings.DATABASE_URL_rabbitmq)


async def setup_channel(connect: AbstractConnection):
    """Открывает канал с publisher-подтверждениями и объявляет обменник.

    Args:
        connect: активное соединение с RabbitMQ.

    Returns:
        Кортеж (канал, exchange order_exchange).
    """
    channel = await connect.channel(publisher_confirms=True)
    exchange = await channel.declare_exchange(EXCHANGE_NAME, durable=True)
    await channel.set_qos(prefetch_count=50)

    return channel, exchange


async def declare_dlx_exchange(channel: AbstractChannel):
    """Объявляет durable-обменник dead-letter (offer.dlx).

    Args:
        channel: открытый канал RabbitMQ.

    Returns:
        Объявленный exchange.
    """
    return await channel.declare_exchange(DLX_EXCHANGE, durable=True)


async def declare_order_queue(
        channel: AbstractChannel,
        exchange: AbstractExchange
         ):
    """Объявляет quorum-очередь offer_queue и привязывает её к обменнику.

    Args:
        channel: открытый канал RabbitMQ.
        exchange: обменник для привязки очереди.

    Returns:
        Объявленная и привязанная очередь.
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
    """Объявляет dead-letter-очередь offer_dlq и привязывает её к DLX.

    Args:
        channel: открытый канал RabbitMQ.
        exchange: DLX-обменник для привязки очереди.

    Returns:
        Объявленная и привязанная DLQ-очередь.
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
    """Объявляет retry-очередь с TTL и повторной доставкой в основную очередь.

    Args:
        channel: открытый канал RabbitMQ.

    Returns:
        Объявленная retry-очередь.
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
    """Публикует JSON-сообщение с persistent-доставкой в обменник.

    Args:
        exchange: обменник RabbitMQ.
        routing_key: ключ маршрутизации.
        data: тело события (dict).
        event_id: идентификатор для message_id (дедупликация на уровне брокера).

    Returns:
        Confirmation публикации от брокера.
    """
    message = aio_pika.Message(
        json.dumps(data, ensure_ascii=False).encode(),
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        message_id=event_id,  # дедупликация на уровне брокера
        )
    return await exchange.publish(
        message,
        routing_key=routing_key,
        )
