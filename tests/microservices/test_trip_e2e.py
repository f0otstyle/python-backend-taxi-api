import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import httpx
import pytest


pytestmark = pytest.mark.skipif(
    os.getenv("TAXI_E2E") != "1", reason="Requires an isolated microservice Compose project"
)

ROOT = Path(__file__).resolve().parents[2]
PORTS = {"auth": 8001, "order": 8000, "offer": 8002, "driver": 8003, "ride": 8004, "payment": 8081}


@pytest.fixture
def api():
    with httpx.Client(timeout=5, trust_env=False) as client:
        def request(service, method, path, *, token=None, status=200, **kwargs):
            port = os.getenv(f"{service.upper()}_PORT", str(PORTS[service]))
            headers = kwargs.pop("headers", {})
            if token is not None:
                headers = {**headers, "Authorization": f"Bearer {token}"}
            response = client.request(
                method, f"http://127.0.0.1:{port}{path}", headers=headers, **kwargs
            )
            expected = (status,) if isinstance(status, int) else status
            assert response.status_code in expected, (service, method, path, response.status_code)
            return response.json() if response.content else None
        yield request


def register(api):
    unique = uuid4().hex[:12]
    credentials = {
        "username": f"taxi_{unique}",
        "email": f"taxi_{unique}@example.com",
        "password": f"Test!{uuid4().hex}",
    }
    registered = api("auth", "POST", "/auth/registrate", json=credentials, status=201)
    logged_in = api("auth", "POST", "/auth/login", json=credentials)
    token = logged_in["access_token"]
    user_id = int(registered["user"]["id"])
    assert api("auth", "GET", "/auth/users/me", token=token) == {"id": user_id}
    return user_id, token


def compose_exec(*args, input, timeout=15):
    project = os.environ["TAXI_COMPOSE_PROJECT"]
    if not project.startswith("taxi-e2e-"):
        raise RuntimeError("Integration fixtures require a dedicated taxi-e2e-* project")
    command = ["docker", "compose", "--project-name", project, "-f", "docker-compose.yaml"]
    if env_file := os.getenv("TAXI_COMPOSE_ENV_FILE"):
        command.extend(["--env-file", env_file])
    command.extend(args)
    result = subprocess.run(
        command, input=input, cwd=ROOT, timeout=timeout, check=True, text=True, capture_output=True
    )
    return result.stdout.strip()


def postgres(database, sql):
    return compose_exec(
        "exec", "-T", "postgres", "psql", "-XAt", "-v", "ON_ERROR_STOP=1",
        "-U", os.getenv("POSTGRES_USER", "pgAdmin"), "-d", database,
        input=sql,
    )


def online_driver(api, lat):
    _, token = register(api)
    profile = api(
        "driver", "POST", "/drivers", token=token, status=201,
        json={"name": "CI Driver", "car": "CI Car"},
    )
    driver_id = profile["id"]
    api(
        "driver", "POST", f"/drivers/status/{driver_id}", token=token,
        json={"status": "online", "lat": lat, "lon": 82.93},
    )
    return driver_id, token


def eventually(check, timeout=25):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        if result := check():
            return result
        sleep(0.25)
    pytest.fail("The expected asynchronous state was not reached")


def passenger(api, amount="1000.00"):
    user_id, token = register(api)
    api("payment", "POST", "/pay/create_card", token=token, status=201)
    api("payment", "POST", "/pay/top-up", token=token, json={"money": amount})
    return user_id, token


def place_order(api, token, lat):
    return api(
        "order", "POST", "/taxi/", token=token, status=201,
        headers={"Idempotency-Key": str(uuid4())},
        json={
            "from_address": "CI pickup", "to_address": "CI destination",
            "pickup_lat": lat, "pickup_lon": 82.93,
            "destination_lat": lat + 0.02, "destination_lon": 82.94,
        },
    )


def own_offer(api, driver_token, order_id):
    return next(
        (offer for offer in api("driver", "GET", "/drivers/offers/me", token=driver_token)
         if offer["order_id"] == order_id),
        None,
    )


def order_state(api, passenger_token, order_id):
    return api("order", "GET", f"/taxi/{order_id}", token=passenger_token)["status"]


def accept(api, driver_token, order_id, status=202):
    offer = eventually(lambda: own_offer(api, driver_token, order_id))
    return api(
        "driver", "POST", f"/drivers/offers/{offer['id']}/accept",
        token=driver_token, status=status,
    )


def finish_ride(api, token, order_id):
    def ride_is_created():
        port = os.getenv("RIDE_PORT", str(PORTS["ride"]))
        response = httpx.get(
            f"http://127.0.0.1:{port}/taxi/{order_id}/ride",
            headers={"Authorization": f"Bearer {token}"}, timeout=5, trust_env=False,
        )
        if response.status_code == 404:
            return False
        assert response.status_code == 200
        return response.json()["status"] == "created"

    eventually(ride_is_created)
    api("ride", "POST", f"/taxi/{order_id}/start", token=token)
    api("ride", "POST", f"/taxi/{order_id}/finish", token=token)


def test_ride_charged_once(api):
    user_id, token = passenger(api)
    driver_id, driver_token = online_driver(api, 54.83)
    order = place_order(api, token, 54.83)
    order_id = order["id"]
    accept(api, driver_token, order_id)
    eventually(lambda: own_offer(api, driver_token, order_id)["status"] == "assigned")
    assert api("driver", "GET", f"/drivers/{driver_id}", token=driver_token)["status"] == "busy"
    api(
        "driver", "POST", f"/drivers/status/{driver_id}", token=driver_token,
        json={"status": "offline"}, status=409,
    )
    finish_ride(api, token, order_id)
    eventually(lambda: order_state(api, token, order_id) == "completed")
    eventually(lambda: api(
        "driver", "GET", f"/drivers/{driver_id}", token=driver_token
    )["status"] == "online")
    api("ride", "POST", f"/taxi/{order_id}/finish", token=token, status=409)

    # Повтор той же оплаты с новым идентификатором события проверяет дедупликацию по order_id.
    event_id = str(uuid4())
    compose_exec(
        "exec", "-T", "kafka", "/opt/kafka/bin/kafka-console-producer.sh",
        "--bootstrap-server", "kafka:9092", "--topic", "payment.events",
        input=json.dumps({
            "event_id": event_id,
            "event_type": "payment.events",
            "payload": {
                "order_id": order_id, "user_id": user_id,
                "driver_id": driver_id, "price": str(order["price"]),
            },
        }) + "\n",
    )
    eventually(lambda: postgres(
        "payment_db", f"SELECT count(*) FROM procces_event WHERE event_id = '{event_id}';"
    ) == "1")
    result = api("payment", "GET", "/pay/balance", token=token)
    assert result["user_id"] == user_id
    assert Decimal(result["balance"]) == Decimal("1000.00") - Decimal(order["price"])
    assert postgres("payment_db", f"SELECT count(*) FROM payments WHERE order_id = {order_id};") == "1"


def test_two_drivers_one_order_and_one_driver_two_orders(api):
    _, token = passenger(api)
    _, driver_a = online_driver(api, 54.98)
    _, driver_b = online_driver(api, 54.98)
    order_id = place_order(api, token, 54.98)["id"]
    for driver in (driver_a, driver_b):
        eventually(lambda: own_offer(api, driver, order_id))
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [
            pool.submit(accept, api, driver, order_id, (202, 409)) for driver in (driver_a, driver_b)
        ]
        for request in requests:
            request.result()
    eventually(lambda: {
        own_offer(api, driver_a, order_id)["status"],
        own_offer(api, driver_b, order_id)["status"],
    } == {"assigned", "rejected"})

    _, driver = online_driver(api, 55.15)
    orders = [place_order(api, token, 55.15)["id"] for _ in range(2)]
    for order_id in orders:
        eventually(lambda: own_offer(api, driver, order_id))
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(accept, api, driver, order_id, (202, 409)) for order_id in orders]
        for request in requests:
            request.result()
    def assigned_at_most_once():
        states = sorted(own_offer(api, driver, order_id)["status"] for order_id in orders)
        return states in (["assigned", "pending"], ["assigned", "rejected"])
    eventually(assigned_at_most_once)
    assert sorted(order_state(api, token, order_id) for order_id in orders) == ["accepted", "created"]


def test_cancel_before_assignment_keeps_history(api):
    _, token = passenger(api)
    order_id = place_order(api, token, 55.32)["id"]
    for _ in range(2):
        api("order", "DELETE", f"/taxi/{order_id}", token=token, status=204)
    history = api("order", "GET", "/taxi/history", token=token)
    assert any(order["id"] == order_id and order["status"] == "cancelled" for order in history)


def test_passenger_can_read_search_for_own_order(api):
    _, owner = passenger(api)
    _, other = register(api)
    order_id = place_order(api, owner, 55.74)["id"]
    path = f"/offers/{order_id}"

    def search_with_status(expected):
        rows = api("offer", "GET", path, token=owner, status=(200, 404))
        return isinstance(rows, list) and any(
            row["order_id"] == order_id and row["status"] == expected for row in rows
        )

    eventually(lambda: search_with_status("pending"))
    api("offer", "GET", path, token=other, status=404)
    api("offer", "GET", path, status=401)

    api("order", "DELETE", f"/taxi/{order_id}", token=owner, status=204)
    eventually(lambda: search_with_status("cancelled"))


def test_busy_drivers_do_not_hide_an_available_driver(api):
    _, token = passenger(api)
    _, available = online_driver(api, 55.84)
    busy_ids = postgres("driver_db", """
        INSERT INTO drivers (name, car, rating, status)
        SELECT 'CI Busy', 'CI Car', 5, 'busy' FROM generate_series(1, 10)
        RETURNING id;
    """).splitlines()[:10]
    points = [part for driver_id in busy_ids for part in ("82.93", "55.83", f"drivers:{int(driver_id)}")]
    compose_exec("exec", "-T", "redis", "redis-cli", "GEOADD", "taxi:drivers:geo", *points, input="")
    order_id = place_order(api, token, 55.83)["id"]
    assert eventually(lambda: own_offer(api, available, order_id))["status"] == "pending"


def test_insufficient_funds_at_settlement_goes_to_terminal_state(api):
    _, token = passenger(api, "350.00")
    _, driver_a = online_driver(api, 55.49)
    _, driver_b = online_driver(api, 55.66)
    first = place_order(api, token, 55.49)
    second = place_order(api, token, 55.66)
    for order, driver in ((first, driver_a), (second, driver_b)):
        accept(api, driver, order["id"])
        eventually(lambda: own_offer(api, driver, order["id"])["status"] == "assigned")
        finish_ride(api, token, order["id"])
        expected = "completed" if order is first else "payment_failed"
        eventually(lambda: order_state(api, token, order["id"]) == expected)
    assert Decimal(api("payment", "GET", "/pay/balance", token=token)["balance"]) == 0


def test_driver_profile_is_bound_to_one_account(api):
    user_id, token = register(api)
    payload = {"name": "CI Driver", "car": "CI Car"}
    profile = api("driver", "POST", "/drivers", token=token, json=payload, status=201)
    assert profile["status"] == "offline"
    api("driver", "POST", "/drivers/", token=token, json=payload, status=409)
    assert api("driver", "GET", f"/drivers/{profile['id']}", token=token)["id"] == profile["id"]
    assert postgres(
        "driver_db", f"SELECT count(*) FROM drivers WHERE auth_user_id = {user_id};"
    ) == "1"


def test_upgrade_existing_order_database():
    database = f"order_upgrade_{uuid4().hex[:12]}"
    postgres("postgres", f"CREATE DATABASE {database};")
    postgres(database, """
        CREATE TABLE order_taxi (
            id integer GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            idempotency_key varchar(256) NOT NULL UNIQUE,
            from_address varchar(256) NOT NULL,
            to_address varchar(256) NOT NULL,
            driver_id integer,
            user_id integer NOT NULL,
            price numeric(10,2) NOT NULL,
            created_at timestamp DEFAULT now(),
            pickup_lat double precision,
            pickup_lon double precision,
            destination_lat double precision,
            destination_lon double precision,
            status varchar(20) NOT NULL
        );
        INSERT INTO order_taxi
            (idempotency_key, from_address, to_address, driver_id, user_id, price, status) VALUES
            ('old-1', 'A', 'B', 35, 40, 350, 'accepted'),
            ('old-2', 'A', 'B', 35, 41, 350, 'created');
    """)
    for auto_migrate in ("true", "false"):
        compose_exec(
            "run", "--rm", "--no-deps",
            "-e", f"POSTGRES_DB={database}", "-e", f"AUTO_MIGRATE_SCHEMA={auto_migrate}",
            "order-service", "python", "-m", "schema_migration", input="", timeout=60,
        )
    assert postgres(database, "SELECT version_num FROM alembic_version;") == "0002_outbox_age"
    assert postgres(database, "SELECT count(*) FROM order_taxi;") == "2"
    postgres(database, """
        DO $$
        BEGIN
            UPDATE order_taxi SET status = 'accepted' WHERE user_id = 41;
            RAISE EXCEPTION 'Missing active-driver unique index';
        EXCEPTION WHEN unique_violation THEN
            NULL;
        END
        $$;
    """)
