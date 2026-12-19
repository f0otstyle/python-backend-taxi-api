from config import settings
from kafka import create_kafka_producer
from outbox_delivery import relay_outbox
from repositories import OrderTaxiRepository
from rabbitmq import connect_rabbitmq, event_publish_json, setup_channel

class OutboxPatt:
    def __init__(self, db_session_factory):
        self.db_session_factory = db_session_factory

    async def outbox(self, ready):
        await relay_outbox(
            self.db_session_factory,
            OrderTaxiRepository,
            create_kafka_producer(settings.DATABASE_URL_kafka),
            ready,
            connect_rabbit=connect_rabbitmq,
            setup_channel=setup_channel,
            publish_rabbit=event_publish_json,
        )
