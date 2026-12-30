"""Step 3: the gate and the deadline in front of every endpoint that calls Claude."""
import asyncio
import json
import os
import time

import httpx2
import pytest

from reliability import Gate

KEY = "test-key"
TICKET = {"text": "Order ord_0001 was charged twice."}
QUESTION = {"customer_id": "cust_001", "question": "Where is ord_0001?"}
CALLS = [("/v1/triage", TICKET), ("/v1/ask", QUESTION), ("/v1/reply/stream", TICKET)]


@pytest.fixture(scope="module")
def running(server, orders, serving):
    import app as module
    os.environ["RESOLVEDESK_KEY"] = KEY
    original = module.orders_http
    module.orders_http = lambda: original(orders[1])
    web, thread, url = serving(module.app)
    yield url
    web.should_exit = True
    thread.join()
    module.orders_http = original


@pytest.fixture
def app(running, mock):
    """The module app.py. Each test gets a new gate with one place at work and one to wait."""
    import app as module
    mock.pace, mock.left, mock.delay = 0.005, 0, 0
    before, module.app.state.gate = module.app.state.gate, Gate(1, 1)
    yield module
    module.app.state.gate, mock.pace, mock.delay = before, 0.005, 0


def together(url, calls, apart=0.05):
    """Send the calls shortly after each other. Gives (status, seconds, text) for each."""
    async def one(http, number, path, body):
        await asyncio.sleep(number * apart)
        start = time.monotonic()
        r = await http.post(path, json=body)
        return r.status_code, time.monotonic() - start, r

    async def go():
        async with httpx2.AsyncClient(base_url=url, headers={"Authorization": f"Bearer {KEY}"}, timeout=20) as http:
            return await asyncio.gather(*(one(http, n, *call) for n, call in enumerate(calls)))
    return asyncio.run(go())


def last_event(response) -> dict:
    return json.loads([line[5:] for line in response.text.splitlines() if line.startswith("data:")][-1])


@pytest.mark.parametrize("path, body", CALLS)
def test_door_one_works_one_waits_one_is_refused(running, app, mock, path, body):
    mock.delay = 0.4
    first, second, third = together(running, [(path, body)] * 3)
    assert (first[0], second[0], third[0]) == (200, 200, 503)
    assert second[1] > first[1] + 0.2  # it has waited for the first one
    assert third[1] < 0.3 and third[2].headers["retry-after"] == "10"
    assert third[2].json() == {"type": "error", "code": "busy", "retry": True}
    assert app.app.state.gate.inside == 0


def test_door_a_refused_request_costs_nothing(running, app, mock):
    app.app.state.gate = Gate(0, 0)
    assert {r[0] for r in together(running, CALLS)} == {503} and mock.seen == []
    receipt = httpx2.post(running + "/v1/receipts", data={"customer_id": "cust_001"}, files={"file": b"%PDF-"},
                          headers={"Authorization": f"Bearer {KEY}"})
    assert receipt.status_code == 503


@pytest.mark.parametrize("path, body", CALLS)
def test_door_waiting_counts_towards_the_deadline(running, app, mock, monkeypatch, path, body):
    monkeypatch.setattr(app, "REQUEST_SECONDS", 0.5)
    app.app.state.gate = Gate(0, 1)  # nobody ever leaves
    status, seconds, response = together(running, [(path, body)])[0]
    assert status == 504 and 0.4 < seconds < 1.2 and response.json()["code"] == "timeout"
    assert app.app.state.gate.inside == 0 and mock.seen == []


@pytest.mark.parametrize("path, body", CALLS)
def test_door_retries_count_towards_the_deadline(running, app, mock, monkeypatch, path, body):
    monkeypatch.setattr(app, "REQUEST_SECONDS", 0.8)
    mock.next = ["429"] * 3  # each one asks for a pause of one second
    status, seconds, _ = together(running, [(path, body)])[0]
    assert status == 504 and seconds < 1.5 and len(mock.seen) == 1


def test_door_a_running_stream_has_the_same_deadline(running, app, mock, monkeypatch):
    monkeypatch.setattr(app, "REQUEST_SECONDS", 0.6)
    mock.pace = 0.1  # the whole answer would take several seconds
    status, seconds, response = together(running, [CALLS[2]])[0]
    assert status == 200 and seconds < 1.5  # the 200 went out before the time was up
    assert last_event(response) == {"type": "error", "code": "timeout", "retry": True}
    assert app.app.state.gate.inside == 0


def test_door_a_stream_keeps_its_place_until_the_last_word(running, app, mock):
    mock.pace = 0.02
    stream, refused, _ = together(running, [CALLS[2], CALLS[0], CALLS[0]], apart=0.1)
    assert last_event(stream[2]) == {"type": "done"}
    assert refused[0] == 200 and refused[1] > stream[1] - 0.2


def test_door_a_failure_gives_the_place_back(running, app, mock):
    mock.next = ["400", "400", "400"]
    assert [together(running, [call])[0][0] for call in CALLS] == [500, 500, 500]
    assert app.app.state.gate.inside == 0


def test_door_a_reader_who_leaves_gives_the_place_back(running, app, mock):
    mock.pace = 0.05
    with httpx2.Client(base_url=running, headers={"Authorization": f"Bearer {KEY}"}) as http:
        with http.stream("POST", "/v1/reply/stream", json=TICKET) as response:
            next(response.iter_lines())
            assert app.app.state.gate.inside == 1
    end = time.monotonic() + 2
    while app.app.state.gate.inside and time.monotonic() < end:
        time.sleep(0.01)
    assert app.app.state.gate.inside == 0
