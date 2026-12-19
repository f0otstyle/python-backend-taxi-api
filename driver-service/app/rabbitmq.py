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
    """Устанавливает устойчивое (robust) соединение с RabbitMQ.

    Returns:
        AbstractConnection: Соединение с автоматическим переподключением.
    """
    return await aio_pika.connect_robust(settings.DATABASE_URL_rabbitmq)


async def setup_channel(connect: AbstractConnection):
    """Открывает канал с publisher-confirms и объявляет основной exchange.

    Args:
        connect: Установленное соединение с RabbitMQ.

    Returns:
        Кортеж (канал, exchange); на канале задан QoS prefetch_count=50.
    """
    channel = await connect.channel(publisher_confirms=True)
    exchange = await channel.declare_exchange(EXCHANGE_NAME, durable=True)
    await channel.set_qos(prefetch_count=50)

    return channel, exchange


async def declare_dlx_exchange(channel: AbstractChannel):
    """Объявляет durable-exchange для dead-letter сообщений.

    Args:
        channel: Канал RabbitMQ.

    Returns:
        AbstractExchange: Объявленный DLX-exchange.
    """
    return await channel.declare_exchange(DLX_EXCHANGE, durable=True)


async def declare_order_queue(
        channel: AbstractChannel,
        exchange: AbstractExchange
         ):
    """Объявляет quorum-очередь офферов и привязывает её к exchange.

    Args:
        channel: Канал RabbitMQ.
        exchange: Exchange для привязки по ключу offer.search.

    Returns:
        AbstractQueue: Объявленная и привязанная очередь.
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
    """Объявляет очередь dead-letter и привязывает её к DLX-exchange.

    Args:
        channel: Канал RabbitMQ.
        exchange: DLX-exchange для привязки очереди.

    Returns:
        AbstractQueue: Объявленная DLQ-очередь.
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
    """Объявляет retry-очередь с TTL и возвратом в основную очередь через DLX.

    Аргументы очереди задают задержку RETRY_TTL_MS, после которой сообщение
    уходит dead-letter-ом обратно в основной exchange.

    Args:
        channel: Канал RabbitMQ.

    Returns:
        AbstractQueue: Объявленная retry-очередь.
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
    """Публикует JSON-сообщение в exchange как persistent.

    message_id события используется для дедупликации на уровне брокера.

    Args:
        exchange: Exchange для публикации.
        routing_key: Ключ маршрутизации сообщения.
        data: Сериализуемый в JSON payload события.
        event_id: Идентификатор события (message_id для дедупликации).
    """
    message = aio_pika.Message(
        json.dumps(data, ensure_ascii=False).encode(),
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        message_id=event_id,  # дедупликация на уровне брокера
        )
    await exchange.publish(
        message,
        routing_key=routing_key,
        )
