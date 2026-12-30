"""Step 3: the key, and when to ask again."""
import asyncio
from types import SimpleNamespace

import httpx
import pytest

import crm_client
from crm_client import CRMClient, idempotency_key

OK = httpx.Response(201, json={"id": "ref_1"})


@pytest.fixture
def waits(monkeypatch):
    """No real waiting. Gives the list of waiting times. The random part is always the largest possible."""
    found = []

    async def sleep(seconds):
        found.append(seconds)

    # only for this module. A mock server in another thread also sleeps, and must go on doing so
    monkeypatch.setattr(crm_client, "asyncio", SimpleNamespace(sleep=sleep))
    monkeypatch.setattr(crm_client.random, "uniform", lambda low, high: high)
    return found


def talk(plan, call=lambda crm: crm.refund("ord_0001", 100, "k1"), **options):
    """Run one call against planned answers. Gives the result or the exception, and the requests that were sent."""
    sent, plan = [], list(plan)

    def answer(request):
        sent.append(request)
        event = plan.pop(0)
        if isinstance(event, type):
            raise event("planned")
        return event if isinstance(event, httpx.Response) else httpx.Response(event, json={})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://orders") as http:
            return await call(CRMClient(http, **options))
    try:
        return asyncio.run(go()), sent
    except httpx.HTTPError as e:
        return e, sent


KEY = idempotency_key("shop", "ticket_1", "refund", "ord_0001")


def test_key_is_the_same_on_every_run():
    assert KEY == idempotency_key("shop", "ticket_1", "refund", "ord_0001") and 1 <= len(KEY) <= 255
    assert "ticket_1" not in KEY


@pytest.mark.parametrize("other", [("shop_2", "ticket_1", "refund", "ord_0001"), ("shop", "ticket_2", "refund", "ord_0001"),
                                   ("shop", "ticket_1", "cancel", "ord_0001"), ("shop", "ticket_1", "refund", "ord_0021")])
def test_key_changes_with_every_part(other):
    assert idempotency_key(*other) != KEY


def test_key_keeps_the_parts_apart():
    assert idempotency_key("a:b", "c", "refund", "o") != idempotency_key("a", "b:c", "refund", "o")


@pytest.mark.parametrize("trouble", [httpx.ReadTimeout, httpx.ConnectError, 429, 500, 502, 503, 504])
def test_refund_is_repeated_with_the_same_key(waits, trouble):
    result, sent = talk([trouble, trouble, OK])
    assert result == {"id": "ref_1"} and len(sent) == 3
    assert {r.headers["idempotency-key"] for r in sent} == {"k1"} and len({r.content for r in sent}) == 1


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 422])
def test_a_clear_no_is_not_repeated(waits, status):
    result, sent = talk([status, OK])
    assert result.response.status_code == status and len(sent) == 1 and waits == []


@pytest.mark.parametrize("trouble", [httpx.ReadTimeout, 503])
def test_a_post_without_a_key_is_never_repeated(waits, trouble):
    result, sent = talk([trouble, OK], lambda crm: crm._request("POST", "/orders/ord_0001/refunds", json={}))
    assert isinstance(result, httpx.HTTPError) and len(sent) == 1


def test_get_is_repeated_and_the_last_error_comes_out(waits):
    result, sent = talk([503] * 9, lambda crm: crm.get_order("ord_0001"))
    assert result.response.status_code == 503 and len(sent) == 4


def test_waits_grow_and_have_a_limit(waits):
    talk([503] * 7, max_attempts=7)
    assert waits == [0.5, 1, 2, 4, 8, 8]


def test_the_wait_is_random(monkeypatch):
    ranges = []
    monkeypatch.setattr(crm_client.random, "uniform", lambda low, high: ranges.append((low, high)) or 0)
    talk([503, OK])
    assert ranges[0] == (0, 0.5)


def test_retry_after_is_a_minimum(waits):
    talk([httpx.Response(503, headers={"retry-after": "3"}), httpx.Response(429, headers={"retry-after": "soon"}), OK])
    assert waits == [3.5, 1]


def test_a_very_long_retry_after_means_give_up(waits):
    result, sent = talk([httpx.Response(429, headers={"retry-after": "3600"}), OK])
    assert result.response.status_code == 429 and len(sent) == 1 and waits == []
