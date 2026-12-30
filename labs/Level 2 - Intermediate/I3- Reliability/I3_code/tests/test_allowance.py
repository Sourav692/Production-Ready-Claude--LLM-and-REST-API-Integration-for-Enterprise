"""Steps 4 and 5: how many calls one request may cause, and which limit a 429 is about."""
import asyncio
import os
import time

import anthropic
import httpx
import httpx2
import pytest

import first_call
from reliability import Allowance, OverAllowance, allowance, count_http, guard_claude, which_limit

HELLO = {"model": "claude-sonnet-5-6", "max_tokens": 50, "messages": [{"role": "user", "content": "Hi"}]}


def claude(calls, work, **options):
    """Run work(client) with an allowance. Gives the used calls."""
    async def go():
        mine = Allowance(calls)
        allowance.set(mine)
        async with anthropic.AsyncAnthropic(middleware=[guard_claude], **options) as client:
            try:
                async with asyncio.timeout(8):
                    await work(client)
            finally:
                go.used = mine.used
    go.used = None
    try:
        asyncio.run(go())
        return go.used, None
    except (anthropic.APIError, OverAllowance, TimeoutError) as e:
        return go.used, e


# Step 4
def test_allowance_stops_the_call_after_the_last_one():
    mine = Allowance(2)
    mine.take()
    mine.take()
    with pytest.raises(OverAllowance):
        mine.take()
    assert mine.used == 2


def test_allowance_counts_the_retries_of_the_sdk(mock):
    mock.next = ["529", "529"]
    used, error = claude(10, lambda c: c.messages.create(**HELLO))
    assert (used, error, len(mock.seen)) == (3, None, 3)


def test_allowance_ends_the_retries_of_the_sdk(mock):
    mock.next = ["529"] * 5
    used, error = claude(2, lambda c: c.messages.create(**HELLO), max_retries=5)
    assert isinstance(error, OverAllowance) and len(mock.seen) == 2


def test_allowance_covers_streams_too(mock):
    async def work(client):
        async with first_call.stream_claude(client, HELLO["messages"]) as stream:
            await first_call.last_message(stream)
    mock.next = ["529"] * 5
    assert isinstance(claude(2, work, max_retries=5)[1], OverAllowance) and len(mock.seen) == 2


def test_allowance_is_shared_by_parallel_tasks():
    async def go():
        allowance.set(Allowance(3))
        transport = httpx.MockTransport(lambda request: httpx.Response(200))
        async with httpx.AsyncClient(transport=transport, event_hooks={"request": [count_http]}) as http:
            return await asyncio.gather(*(http.get("http://orders") for _ in range(5)), return_exceptions=True)
    results = asyncio.run(go())
    assert [type(r).__name__ for r in results].count("OverAllowance") == 2


def test_allowance_belongs_to_one_request():
    async def request(calls):
        allowance.set(Allowance(calls))
        await asyncio.sleep(0.01)
        return allowance.get().calls

    async def go():
        return await asyncio.gather(request(1), request(2))
    assert asyncio.run(go()) == [1, 2]


def test_allowance_programs_without_one_run_freely(mock):
    async def go():
        async with anthropic.AsyncAnthropic(middleware=[guard_claude]) as client:
            await client.messages.create(**HELLO)
    asyncio.run(go())
    assert len(mock.seen) == 1


@pytest.fixture(scope="module")
def running(server, orders, serving):
    import app as module
    os.environ["RESOLVEDESK_KEY"] = "test-key"
    original = module.orders_http
    module.orders_http = lambda: original(orders[1])
    web, thread, url = serving(module.app)
    yield url
    web.should_exit = True
    thread.join()
    module.orders_http = original


@pytest.mark.parametrize("calls, status", [(3, 200), (2, 502)])
def test_allowance_counts_claude_and_the_orders_api_together(running, mock, monkeypatch, calls, status):
    monkeypatch.setattr("app.MAX_CALLS", calls)  # question, order, answer
    r = httpx2.post(running + "/v1/ask", json={"customer_id": "cust_001", "question": "Where is ord_0001?"},
                    headers={"Authorization": "Bearer test-key"}, timeout=20)
    assert r.status_code == status
    if status == 502:
        assert r.json() == {"type": "error", "code": "needs_person", "retry": False} and len(mock.seen) == 1


def test_wait_too_long_is_an_error_now(mock):
    mock.next = ["long_wait"]
    start = time.monotonic()
    used, error = claude(10, lambda c: c.messages.create(**HELLO))
    assert isinstance(error, anthropic.RateLimitError) and used == 1 and time.monotonic() - start < 1


def test_wait_a_short_one_is_respected(mock):
    mock.next = ["429"]
    start = time.monotonic()
    assert claude(10, lambda c: c.messages.create(**HELLO)) == (2, None) and time.monotonic() - start >= 1


@pytest.mark.parametrize("header", ["Wed, 21 Oct 2026 07:28:00 GMT", "soon"])
def test_wait_a_header_without_a_number_breaks_nothing(header):
    async def call_next(request):
        return httpx2.Response(429, headers={"retry-after": header})
    response = asyncio.run(guard_claude(None, call_next))
    assert "x-should-retry" not in response.headers


# Step 5
@pytest.mark.parametrize("event, name", [
    ("ramp_limit", "ramp"), ("spend_limit", "spend"), ("input_limit", "input-tokens"),
    ("output_limit", "output-tokens"), ("long_wait", "requests"), ("429", "unknown")])
def test_limit_has_a_name_in_the_log(mock, caplog, event, name):
    mock.next = [event]
    used, error = claude(10, lambda c: first_call.call_claude_async(c, HELLO["messages"]), max_retries=0)
    assert which_limit(error) == name and f"status=429 limit={name} " in caplog.text


@pytest.mark.parametrize("code, name", [("contract_spend_limit_reached", "spend"),
                                        ("schema_compilation_rate_limit_exceeded", "schemas")])
def test_limit_knows_the_rare_codes(code, name):
    body = {"type": "error", "error": {"type": "rate_limit_error", "message": "x", "details": {"error_code": code}}}

    async def go():
        transport = httpx2.MockTransport(lambda request: httpx2.Response(429, json=body))
        async with anthropic.AsyncAnthropic(max_retries=0, http_client=httpx2.AsyncClient(transport=transport)) as client:
            await client.messages.create(**HELLO)
    with pytest.raises(anthropic.RateLimitError) as e:
        asyncio.run(go())
    assert which_limit(e.value) == name
    from app import classify
    assert classify(e.value)[1].retry == (name != "spend")


def test_limit_other_errors_have_none(mock, caplog):
    mock.next = ["529"]
    claude(10, lambda c: first_call.call_claude_async(c, HELLO["messages"]), max_retries=0)
    assert "status=529" in caplog.text and "limit=" not in caplog.text
