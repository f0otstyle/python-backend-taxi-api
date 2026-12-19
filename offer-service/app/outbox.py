from config import settings
from kafka import create_kafka_producer
from outbox_delivery import relay_outbox
from repositories import OfferRepository


class OutboxPatt:
    def __init__(self, db_session_factory):
        self.db_session_factory = db_session_factory

    async def outbox(self, ready):
        await relay_outbox(
            self.db_session_factory,
            OfferRepository,
            create_kafka_producer(settings.DATABASE_URL_kafka),
            ready,

        )
