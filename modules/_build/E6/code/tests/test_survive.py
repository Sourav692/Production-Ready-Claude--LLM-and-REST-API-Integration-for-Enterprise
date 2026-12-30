"""Steps 5 and 6: pauses that are longer than the outage, and a breaker for a slow neighbour."""
import asyncio
from types import SimpleNamespace

import httpx
import pytest

import crm_client
import gateway
import worker
from crm_client import CRMClient


def test_the_shortest_pauses_are_longer_than_the_outage():
    assert worker.patience("ticket", luck=0) * 60 / worker.RETRY_SECONDS >= worker.SURVIVE


def test_the_longest_pauses_are_still_short():
    assert worker.patience("ticket", luck=1) * 60 / worker.RETRY_SECONDS <= 900


def test_each_pause_is_twice_as_long():
    assert [worker.pause(n, 1) / worker.RETRY_SECONDS for n in (1, 2, 3, 4)] == pytest.approx([1, 2, 4, 8])


def test_jobs_do_not_return_together():
    assert worker.pause(1, 0) < worker.pause(1, 0.5) < worker.pause(1, 1)


@pytest.fixture
def clock():
    return SimpleNamespace(now=0.0)


@pytest.fixture
def api(monkeypatch, clock):
    """An Orders API that we control: api.answer is a status or an exception, api.seen counts requests."""
    async def no_waiting(seconds):
        pass

    monkeypatch.setattr(crm_client, "asyncio", SimpleNamespace(sleep=no_waiting))
    state = SimpleNamespace(answer=200, seen=0, breaker=gateway.Breaker(clock=lambda: clock.now))

    def handle(request):
        state.seen += 1
        if isinstance(state.answer, Exception):
            raise state.answer
        return httpx.Response(state.answer, json={"id": "ord_0001"})

    def get(times=1, breaker=state.breaker, refund=False):
        async def go():
            ends = []
            async with httpx.AsyncClient(transport=httpx.MockTransport(handle), base_url="http://orders") as http:
                for _ in range(times):
                    crm = CRMClient(http, breaker=breaker)  # a new client each time, as in a program with many tasks
                    try:
                        await (crm.refund("ord_0001", 100, "key-1") if refund else crm.get_order("ord_0001"))
                        ends.append("ok")
                    except Exception as e:
                        ends.append(type(e).__name__)
            return ends
        return asyncio.run(go())

    state.get = get
    return state


def test_a_healthy_api_notices_nothing(api):
    assert api.get(10) == ["ok"] * 10 and api.seen == 10


def test_after_five_failures_nothing_is_sent(api):
    api.answer = httpx.ReadTimeout("slow")
    assert "ok" not in api.get(10) and api.seen == 5


def test_a_server_error_counts_too(api):
    api.answer = 503
    api.get(10)
    assert api.seen == 5


def test_a_404_is_an_answer_and_no_failure(api):
    api.answer = 404
    api.get(10)
    assert api.seen == 10 and api.breaker.failures == 0


def test_a_429_does_not_open_the_breaker(api):
    api.answer = 429
    api.get(3)
    assert api.breaker.open_until is None


def test_after_the_cooldown_one_request_tests_the_api(api, clock):
    api.answer = httpx.ReadTimeout("slow")
    api.get(3)
    clock.now, api.answer, before = 31, 200, api.seen
    assert api.get(3) == ["ok"] * 3 and api.seen == before + 3


def test_an_open_breaker_stops_a_refund_before_it_is_sent(api):
    api.answer = httpx.ReadTimeout("slow")
    api.get(3)
    before = api.seen
    assert api.get(refund=True) == ["ConnectError"] and api.seen == before


def test_the_first_reason_survives(api):
    """Four attempts of one refund: the breaker opens in between. The caller must still see that an answer was lost."""
    api.answer = httpx.ReadTimeout("slow")
    api.get(1)
    assert api.get(refund=True) == ["ReadTimeout"]


def test_without_a_breaker_it_works_as_before(api):
    api.answer = 503
    api.get(3, breaker=None)
    assert api.seen == 12
