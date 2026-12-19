# Общая RabbitMQ-обвязка (копия драйверского модуля с исправленным config-импортом).
# Нужна релею для ветки broker == 'rabbitmq' (например, будущий order -> ride).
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
    """Устанавливает устойчивое соединение с RabbitMQ (робастный клиент aio_pika).

    Returns:
        AbstractConnection: переподключающееся соединение для релея и consumer'ов.
    """
    return await aio_pika.connect_robust(settings.DATABASE_URL_rabbitmq)


async def setup_channel(connect: AbstractConnection):
    """Открывает канал с publisher confirms и декларирует основной exchange.

    Args:
        connect: соединение с RabbitMQ.

    Returns:
        Tuple (канал с qos=50, durable-exchange order_exchange).
    """
    channel = await connect.channel(publisher_confirms=True, on_return_raises=True)
    exchange = await channel.declare_exchange(EXCHANGE_NAME, durable=True)
    await channel.set_qos(prefetch_count=50)

    return channel, exchange


async def declare_dlx_exchange(channel: AbstractChannel):
    """Декларирует dead-letter exchange offer.dlx для отклонённых сообщений."""
    return await channel.declare_exchange(DLX_EXCHANGE, durable=True)


async def declare_order_queue(
        channel: AbstractChannel,
        exchange: AbstractExchange
         ):
    """Декларирует quorum-очередь offer_queue и биндит её на основной exchange.

    Args:
        channel: канал RabbitMQ.
        exchange: exchange, на который биндится очередь.

    Returns:
        AbstractQueue: очередь с routing_key offer.search.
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
    """Декларирует очередь dead-letter offer_dlq и биндит её на DLX-exchange.

    Args:
        channel: канал RabbitMQ.
        exchange: DLX-exchange, на который биндится очередь.

    Returns:
        AbstractQueue: очередь сбойных сообщений (routing_key offer.dead_letter).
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
    """Декларирует retry-очередь с TTL 5с и dead-lettering обратно в основной exchange.

    Сообщение «отдыхает» в retry-очереди, затем через DLQ-настройки
    возвращается в offer_queue — реализация отложенного ретрая.

    Args:
        channel: канал RabbitMQ.

    Returns:
        AbstractQueue: retry-очередь offer_retry_queue.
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
    """Публикует JSON-сообщение в exchange как персистентное с message_id=event_id.

    Args:
        exchange: целевой exchange.
        routing_key: ключ маршрутизации (для outbox — event_type).
        data: тело события (dict, сериализуется в JSON).
        event_id: uuid события для дедупликации на стороне брокера/консюмера.

    Returns:
        Confirmation: подтверждение брокера (при включённых publisher confirms).
    """
    message = aio_pika.Message(
        json.dumps(data, ensure_ascii=False).encode(),
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        message_id=event_id,  # дедупликация на уровне брокера
        )
    return await exchange.publish(
        message,
        routing_key=routing_key,
        mandatory=True,
        )
