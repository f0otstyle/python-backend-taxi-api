import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest


ROOT = Path(__file__).resolve().parents[2]
PAYMENT_APP = ROOT / "payment-service" / "app"
TEST_ENV = {
    "POSTGRES_USER": "test",
    "POSTGRES_PASSWORD": "test",
    "POSTGRES_DB": "payment_db",
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "1",
    "REDIS_HOST": "127.0.0.1",
    "REDIS_PORT": "1",
    "KAFKA_HOST": "127.0.0.1",
    "KAFKA_PORT": "1",
    "GUEST_USER": "test",
    "GUEST_PASSWORD": "test",
    "RABBITMQ__HOST": "127.0.0.1",
    "RABBITMQ_PORT": "1",
    "JWT_SECRET_KEY": "synthetic-payment-test-key-only-for-local-checking",
    "JWT_ALGORITHM": "HS256",
    "ALLOW_TEST_TOPUP": "false",
    "PYTHONIOENCODING": "utf-8",
}


@pytest.mark.parametrize("check", ["worker", "http"])
def test_payment_service(check):
    result = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), check],
        cwd=Path(__file__).resolve().parent,
        env=os.environ | TEST_ENV,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


class FakeDB:
    def __init__(self, replies=()):
        self.replies = iter(replies)
        self.statements = []
        self.commits = 0

    def record(self, statement):
        from sqlalchemy.dialects import postgresql

        compiled = statement.compile(dialect=postgresql.dialect())
        self.statements.append((str(compiled), compiled.params))

    async def scalar(self, statement):
        self.record(statement)
        return next(self.replies)

    async def execute(self, statement):
        self.record(statement)
        return SimpleNamespace(scalar_one=lambda: object())

    async def scalars(self, statement):
        self.record(statement)
        return SimpleNamespace(one=lambda: object())

    async def commit(self):
        self.commits += 1


async def check_worker():
    from aiokafka import TopicPartition

    import handler_payment
    from models import PaymentORM
    from kafka_delivery import INVALID_EVENTS_TOPIC

    completed = PaymentORM()
    failed = PaymentORM()
    settled_db = FakeDB(["event-1", completed, 1])
    duplicate_db = FakeDB(["event-2", None])
    insufficient_db = FakeDB(["event-3", failed, None])
    databases = iter([settled_db, duplicate_db, insufficient_db])
    sequence = []

    class SessionFactory:
        @asynccontextmanager
        async def begin(self):
            db = next(databases)
            yield db
            await db.commit()
            sequence.append("database commit")

    topic = "payment.events"
    partition = TopicPartition(topic, 0)
    command = {"order_id": 4, "user_id": 7, "driver_id": 8, "price": "25.00"}

    class Consumer:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def __aiter__(self):
            for offset, payload in enumerate([command, command, command | {"order_id": 5}, {}]):
                body = {"event_id": f"event-{offset + 1}", "event_type": topic, "payload": payload}
                yield SimpleNamespace(
                    value=json.dumps(body).encode(), topic=topic, partition=0, offset=offset
                )

        async def commit(self, offsets):
            sequence.append(offsets)

    class Producer:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def send_and_wait(self, topic, *, value):
            assert topic == INVALID_EVENTS_TOPIC
            assert value == {"topic": "payment.events", "partition": 0, "offset": 3}
            sequence.append("quarantine acknowledged")

    ready = asyncio.Event()
    with (
        patch.object(handler_payment, "create_kafka_consumer", return_value=Consumer()),
        patch.object(handler_payment, "create_kafka_producer", return_value=Producer()),
    ):
        await handler_payment.payment_worker(SessionFactory(), ready)

    assert completed.status == "completed"
    assert failed.status == "failed"
    assert settled_db.statements[-1][1]["event_type"] == "payment.completed"
    failed_event = insufficient_db.statements[-1][1]
    assert failed_event["event_type"] == "payment.failed"
    assert failed_event["payload"]["reason"] == "insufficient_funds"
    assert "balance_driver.balance + excluded.balance" in settled_db.statements[-2][0]
    assert not any("balance_driver" in sql for sql, _ in insufficient_db.statements)
    assert len(duplicate_db.statements) == 2
    assert "ON CONFLICT (order_id) DO NOTHING" in duplicate_db.statements[-1][0]
    assert sequence == [
        "database commit", {partition: 1},
        "database commit", {partition: 2},
        "database commit", {partition: 3},
        "quarantine acknowledged", {partition: 4},
    ]
    assert not ready.is_set()


async def check_http():
    import httpx
    import jwt
    from fastapi import FastAPI

    from config import settings
    from database import get_session
    from routing import router

    db = FakeDB([None])
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session] = lambda: db
    token = jwt.encode(
        {
            "sub": "7",
            "iss": "auth-service",
            "aud": "taxi-api",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    ) as client:
        assert (await client.get("/pay/balance")).status_code == 404
        assert (await client.get("/pay/balance/8")).status_code == 403
        assert (await client.post("/pay/top-up", json={"money": "25"})).status_code == 404
        assert (await client.post("/pay/create_card")).status_code == 201
        assert db.commits == 1

        settings.ALLOW_TEST_TOPUP = True
        assert (await client.post("/pay/top-up", json={"money": "0"})).status_code == 422
        assert (await client.post("/pay/top-up/7", json={"money": "25"})).status_code == 200
        assert "balance_client.balance + excluded.balance" in db.statements[-1][0]
        assert db.commits == 2


if __name__ == "__main__":
    sys.path[:0] = [str(PAYMENT_APP), str(ROOT)]
    asyncio.run({"worker": check_worker, "http": check_http}[sys.argv[1]]())
