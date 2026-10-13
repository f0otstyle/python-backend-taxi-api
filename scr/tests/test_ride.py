from decimal import Decimal

from .constants import BASE_URL


def test_cancel_order_success(order_fixture):
    session = order_fixture['session']
    cookie = order_fixture['cookies']
    order_id = order_fixture['response'].json()["id"]

    responce = session.post(f"{BASE_URL}/taxi/{order_id}/cancel",
                            cookies={"my_cookie": cookie}
                            )

    assert responce.status_code == 200


def test_cancel_order_wrong_user(order_fixture, user_cookie_fixture):
    session = order_fixture['session']
    order_id = order_fixture['response'].json()["id"]
    cokkei = user_cookie_fixture['cookies']

    responce = session.post(f"{BASE_URL}/taxi/{order_id}/cancel",
                            cookies={"my_cookie": cokkei}
                            )

    assert responce.status_code == 403

