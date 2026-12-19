import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from aiokafka import TopicPartition

from kafka_delivery import INVALID_EVENTS_TOPIC, consume


class Consumer:
    def __init__(self, records):
        self.records = records
        self.read = []
        self.commit = AsyncMock()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    async def __aiter__(self):
        for record in self.records:
            self.read.append(record.offset)
            yield record


def record(offset, value=None):
    return SimpleNamespace(
        topic="example", partition=2, offset=offset,
        value=value if value is not None
        else b'{"event_id":"id","event_type":"example","payload":{}}',
    )


def test_transient_failure_retries_same_record_before_commit():
    async def run():
        consumer = Consumer([record(7), record(8)])
        producer = AsyncMock()
        process_event = AsyncMock(side_effect=[OSError("database unavailable"), None, None])
        ready = asyncio.Event()
        with patch("kafka_delivery.asyncio.sleep", new=AsyncMock()):
            await consume(consumer, producer, process_event, ready, validate_event=lambda _: None)
        assert process_event.await_count == 3
        assert consumer.read == [7, 8]
        assert [call.args[0] for call in consumer.commit.await_args_list] == [
            {TopicPartition("example", 2): 8},
            {TopicPartition("example", 2): 9},
        ]
        assert not ready.is_set()

    asyncio.run(run())


def test_worker_leaves_offset_uncommitted_on_persistent_database_failure():
    async def run():
        consumer = Consumer([record(7), record(8)])
        process_event = AsyncMock(side_effect=OSError("database unavailable"))
        with patch("kafka_delivery.asyncio.sleep", new=AsyncMock()), pytest.raises(OSError):
            await consume(
                consumer, AsyncMock(), process_event, asyncio.Event(),
                validate_event=lambda _: None,
            )
        assert process_event.await_count == 3
        assert consumer.read == [7]
        consumer.commit.assert_not_awaited()

    asyncio.run(run())


def test_invalid_record_commit_requires_quarantine_confirmation():
    async def run():
        consumer = Consumer([record(7, b"{"), record(8)])
        producer = AsyncMock()
        producer.send_and_wait.side_effect = OSError("broker unavailable")
        process_event = AsyncMock()
        with pytest.raises(OSError):
            await consume(
                consumer, producer, process_event, asyncio.Event(),
                validate_event=lambda _: None,
            )
        producer.send_and_wait.assert_awaited_once_with(
            INVALID_EVENTS_TOPIC, value={"topic": "example", "partition": 2, "offset": 7}
        )
        consumer.commit.assert_not_awaited()
        process_event.assert_not_awaited()

    asyncio.run(run())
