"""The F1 tests, now with a token. Two changed: read_all is async, crm_client logs in."""
import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from conftest import bearer


def walk(api, path="/v1/orders", between=None, **params):
    """Follow cursors to the end. `between` runs after the first page."""
    ids, cursor = [], None
    while True:
        r = api.get(path, params={**params, **({"cursor": cursor} if cursor else {})})
        assert r.status_code == 200, r.text
        ids += [o["id"] for o in r.json()["data"]]
        cursor = r.json()["next_cursor"]
        if cursor is None:
            return ids
        if between:
            between()
            between = None


# --- reading one order
def test_get_order(api):
    r = api.get("/v1/orders/ord_0001")
    assert r.status_code == 200
    assert r.json() == {"id": "ord_0001", "customer_id": "cust_001", "status": "shipped",
                        "amount": 510, "refunded": 0, "created_at": "2026-11-20T00:00:00Z"}
    assert api.get("/v1/orders/nope").status_code == 404


# --- cursor pagination
@pytest.mark.parametrize("limit", [1, 7, 50, 100])
def test_cursor_reads_all_250_once(api, limit):
    ids = walk(api, limit=limit)
    assert len(ids) == 250 and len(set(ids)) == 250
    assert ids == sorted(ids, reverse=True)


def test_insert_and_delete_midway_do_not_disturb_the_walk(api, app):
    def change():
        with sqlite3.connect(app.state.db_path) as db:
            db.execute("INSERT INTO orders VALUES "
                       "('ord_9999','cust_001','open',100,'INR','2026-12-25T00:00:00Z')")
            db.execute("DELETE FROM orders WHERE id = 'ord_0250'")  # already read
    ids = walk(api, limit=50, between=change)
    assert len(ids) == 250 and len(set(ids)) == 250


@pytest.mark.parametrize("cursor", ["garbage", "%%%", "e30=", "WzFd", "é"])
def test_bad_cursor_is_422(api, cursor):
    assert api.get("/v1/orders", params={"cursor": cursor}).status_code == 422


def test_cursor_cannot_move_to_another_filter(api):
    cursor = api.get("/v1/orders", params={"status": "open", "limit": 5}).json()["next_cursor"]
    r = api.get("/v1/orders", params={"status": "shipped", "cursor": cursor})
    assert r.status_code == 422


# --- filters
def test_filters(api):
    assert len(walk(api, status="open")) == 62
    recent = api.get("/v1/orders", params={"created_after": "2026-12-01", "limit": 100}).json()
    assert recent["data"] and all(o["created_at"] > "2026-12-01T00:00:00Z" for o in recent["data"])
    offset = walk(api, created_after="2026-12-01T05:30:00+05:30")
    assert offset == walk(api, created_after="2026-12-01T00:00:00Z")
    assert len(walk(api, created_after="0500-01-01T00:00:00Z")) == 250
    edge = {"created_after": "0001-01-01T00:00:00+05:00"}  # before year 1 in UTC
    assert api.get("/v1/orders", params=edge).status_code == 422


@pytest.mark.parametrize("params", [
    {"staus": "open"}, {"status": "opened"}, {"created_after": "yesterday"},
    {"limit": 0}, {"limit": 101}])
def test_bad_query_is_422(api, params):
    assert api.get("/v1/orders", params=params).status_code == 422


# --- refunds
def test_refund_and_limits(api):
    url = "/v1/orders/ord_0001/refunds"  # order amount is 510
    assert api.post(url, json={"amount": 500}).status_code == 201
    assert api.get("/v1/orders/ord_0001").json()["refunded"] == 500
    assert api.post(url, json={"amount": 11}).status_code == 409
    assert api.post("/v1/orders/nope/refunds", json={"amount": 1}).status_code == 404
    assert api.post("/v1/orders/ord_0003/refunds", json={"amount": 1}).status_code == 409


@pytest.mark.parametrize("body", [{"amount": -5}, {"amount": 0}, {"amount": "500"},
                                  {"amount": 5, "note": "x"}, {}])
def test_bad_refund_is_422(api, body):
    assert api.post("/v1/orders/ord_0001/refunds", json=body).status_code == 422


def test_parallel_refunds_never_pass_the_order_amount(api):
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: api.post(
            "/v1/orders/ord_0001/refunds", json={"amount": 300}).status_code, range(8)))
    assert sorted(codes) == [201] + [409] * 7


# --- versions
def test_v1_shape_survives_v2(api):
    old = api.get("/v1/orders/ord_0070")
    new = api.get("/v2/orders/ord_0070")
    assert old.json()["amount"] == 1200
    assert new.json()["amount"] == {"value": 1200, "currency": "INR"}
    assert "deprecation" in old.headers and "sunset" in old.headers
    assert "deprecation" not in new.headers
    assert walk(api, "/v1/orders") == walk(api, "/v2/orders")


# --- failures and request IDs
def test_503_happens_before_the_work(api, app):
    app.state.chaos.fail_rate = 1
    r = api.post("/v1/orders/ord_0001/refunds", json={"amount": 100})
    assert r.status_code == 503 and r.headers["retry-after"] == "1"
    app.state.chaos.fail_rate = 0
    assert api.get("/v1/orders/ord_0001").json()["refunded"] == 0


def test_delay_happens_after_the_work(api, app, monkeypatch):
    """When the client is still waiting, the refund is already saved."""
    seen = []

    async def look_during_delay(_seconds):
        with sqlite3.connect(app.state.db_path) as db:
            seen.append(db.execute("SELECT COUNT(*) FROM refunds").fetchone()[0])

    monkeypatch.setattr("orders_api.asyncio.sleep", look_during_delay)
    app.state.chaos.slow_rate = 1
    api.post("/v1/orders/ord_0001/refunds", json={"amount": 100})
    assert seen == [1]


def test_request_id(api):
    r = api.get("/v1/orders/ord_0001", headers={"X-Request-ID": "ticket-42"})
    assert r.headers["x-request-id"] == "ticket-42"
    r = api.get("/v1/orders/ord_0001", headers={"X-Request-ID": "bad id with spaces"})
    assert len(r.headers["x-request-id"]) == 32


# --- the clients
def test_read_all_retries_get_but_not_422(monkeypatch):
    import read_all

    async def no_wait(_seconds):
        pass

    monkeypatch.setattr(read_all.asyncio, "sleep", no_wait)
    replies = [httpx.Response(503, headers={"Retry-After": "1"}),
               httpx.ReadTimeout("slow"),
               httpx.Response(200, json={"data": [{"id": "a"}], "next_cursor": "c"}),
               httpx.Response(200, json={"data": [{"id": "b"}], "next_cursor": None}),
               httpx.Response(422, json={"detail": "bad"})]
    calls = []

    def handler(request):
        calls.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def go():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as http:
            assert [o["id"] async for o in read_all.read_all(http)] == ["a", "b"]
            with pytest.raises(httpx.HTTPStatusError):
                [o async for o in read_all.read_all(http, staus="open")]

    asyncio.run(go())
    assert len(calls) == 5  # the 422 was sent once


def test_course_crm_client_works_unchanged(app):
    """Module I2 uses this client, so the API must accept what it sends."""
    from crm_client import CRMClient

    async def go():
        transport = httpx.ASGITransport(app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t/v1",
                                     headers=bearer()) as http:
            crm = CRMClient(http)
            orders = [o async for o in crm.list_orders("cust_001")]
            refund = await crm.refund("ord_0001", 100, key="k1")
            return orders, refund, await crm.get_order("ord_0001")

    orders, refund, order = asyncio.run(go())
    assert len(orders) == 13
    assert refund["amount"] == 100 and order["refunded"] == 100
