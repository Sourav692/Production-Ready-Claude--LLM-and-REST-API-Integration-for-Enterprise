"""Step 2: the Orders API remembers a key and its answer."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import bearer
from fastapi.testclient import TestClient

URL = "/v1/orders/ord_0001/refunds"  # this order costs 510


def pay(api, amount=100, key: str | None = "k1", url=URL):
    return api.post(url, json={"amount": amount}, headers={"Idempotency-Key": key} if key is not None else {})


def refunded(api, order="ord_0001"):
    return api.get(f"/v1/orders/{order}").json()["refunded"]


def test_same_key_gives_the_first_answer_again(api):
    first, second = pay(api), pay(api)
    assert (first.status_code, second.status_code) == (201, 201)
    assert first.json() == second.json() and refunded(api) == 100
    assert "idempotent-replayed" not in first.headers and second.headers["idempotent-replayed"] == "true"


def test_same_key_works_when_nothing_is_left(api):
    first = pay(api, 510)
    assert pay(api, 510).json() == first.json()  # not "Only 0 left to refund"


@pytest.mark.parametrize("amount, url", [(200, URL), (100, "/v1/orders/ord_0021/refunds")])
def test_same_key_for_something_else_is_422(api, amount, url):
    pay(api)
    answer = pay(api, amount, url=url)
    assert answer.status_code == 422 and "already used" in answer.json()["detail"]
    assert refunded(api) == 100 and refunded(api, "ord_0021") == 0


def test_another_key_is_another_refund(api):
    assert pay(api, key="k1").json()["id"] != pay(api, key="k2").json()["id"]
    assert refunded(api) == 200


def test_without_a_key_nothing_changes_for_old_programs(api):
    assert pay(api, key=None).status_code == pay(api, key=None).status_code == 201
    assert refunded(api) == 200


def test_ten_at_the_same_time_are_one_refund(api):
    with ThreadPoolExecutor(10) as pool:
        answers = list(pool.map(lambda _: pay(api), range(10)))
    assert {a.status_code for a in answers} == {201}
    assert len({a.json()["id"] for a in answers}) == 1 and refunded(api) == 100


def test_a_refusal_is_not_remembered(api):
    assert pay(api, 600).status_code == 409
    assert pay(api, 500).status_code == 201


def test_keys_of_two_programs_and_two_customers_do_not_meet(app, api):
    others = [bearer(sub="other", client_id="other"), bearer(sub="cust_001", client_id="shop-app"),
              bearer(sub="cust_002", client_id="shop-app")]
    pay(api)
    codes = [pay(TestClient(app, headers=who), 50).status_code for who in others]
    assert codes == [201, 201, 404]  # cust_002 neither sees nor repeats the refund of cust_001
    assert refunded(api) == 200


def test_the_key_and_the_refund_are_saved_together(app, api, monkeypatch):
    refunded(api)  # creates the tables
    with sqlite3.connect(app.state.db_path) as db:
        db.execute("CREATE TRIGGER broken BEFORE INSERT ON idempotency_keys BEGIN SELECT RAISE(ABORT, 'disk full'); END")
    assert pay(TestClient(app, headers=bearer(), raise_server_exceptions=False)).status_code == 500
    assert refunded(api) == 0


@pytest.mark.parametrize("key", ["", "x" * 256])
def test_supplied_a_useless_key_is_refused(api, key):
    assert pay(api, key=key).status_code == 422 and refunded(api) == 0


def test_supplied_every_second_answer_is_lost(app, api):
    app.state.chaos.lose_refunds = True
    assert [app.state.chaos.loses(status) for status in (201, 200, 409, 201, 201)] == [True, False, False, False, True]
