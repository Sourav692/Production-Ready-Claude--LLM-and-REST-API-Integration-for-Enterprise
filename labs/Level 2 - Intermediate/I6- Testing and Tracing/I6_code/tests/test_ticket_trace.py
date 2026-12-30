"""Step 5: one ticket is one trace, in every program that works on it."""
import asyncio
import json
import os
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

import jobs
from crm_client import CRMClient
from tracing import span, traceparent
from webhook import new_secret, signed_headers

SECRET = os.environ["WEBHOOK_SECRET"]  # set in conftest.py
WEBHOOK = "POST /v1/webhooks/tickets"
STRANGER = "00-" + "a" * 32 + "-" + "b" * 16 + "-01"
REFUND = "Please refund INR 100 for ord_0001. My mail is asha@example.com"


@pytest.fixture
def client(jobs_db):
    import app
    app.hooks.state.secret, app.app.state.key = SECRET, b"test-key"
    return TestClient(app.app, raise_server_exceptions=False)


def send(client, text="The app does not work.", event_id="evt_1", secret=SECRET, headers=None):
    body = json.dumps({"type": "ticket.created",
                       "data": {"ticket_id": "ticket_1", "customer_id": "cust_001", "text": text}}).encode()
    return client.post("/v1/webhooks/tickets", content=body,
                       headers=signed_headers(secret, event_id, body) | (headers or {})).status_code


def parent(child, spans):
    return next((s for s in spans if child.parent and s.context.span_id == child.parent.span_id), None)


def path(last, spans) -> list[str]:
    """The names from this span up to the start of the trace."""
    return [last.name, *path(parent(last, spans), spans)] if last else []


def test_traceparent_is_the_address_of_the_current_span(spans):
    assert traceparent() is None
    with span("work"):
        address = traceparent()
    [work] = spans()
    assert address[:52] == f"00-{work.context.trace_id:032x}-{work.context.span_id:016x}"
    assert int(address[53:], 16) & 1  # the flag "recorded"


def test_span_goes_on_with_the_trace_of_another_program(spans):
    with span("here"):
        address = traceparent()
    with span("there", parent=address):
        pass
    here, there = spans()
    assert there.context.trace_id == here.context.trace_id and there.parent.span_id == here.context.span_id


@pytest.mark.parametrize("address", [None, "", "nonsense"])
def test_span_without_a_usable_parent_starts_a_trace(spans, address):
    with span("work", parent=address):
        pass
    assert spans()[0].parent is None


def test_a_refund_is_one_trace(client, work, spans):
    assert send(client, REFUND) == 202 and work() == ["done"]
    found = [s for s in spans() if s.name != "POST /oauth/token"]
    assert len({s.context.trace_id for s in found}) == 1
    [refund] = spans("POST /v1/orders/{order_id}/refunds")  # the span of the Orders API
    assert refund.attributes["http.response.status_code"] == 201
    assert path(refund, found) == ["POST /v1/orders/{order_id}/refunds", "POST /orders/{order_id}/refunds",
                                   "execute_tool refund_order", "invoke_agent refunds", "process ticket", WEBHOOK]


def test_a_refund_leaves_no_words_of_the_customer(client, work, spans):
    send(client, REFUND), work()
    assert "asha" not in " ".join(s.to_json() for s in spans())


def test_the_event_id_finds_the_trace(client, work, spans):
    send(client), work()
    [start], [attempt] = spans(WEBHOOK), spans("process ticket")
    assert start.attributes["messaging.message.id"] == attempt.attributes["messaging.message.id"] == "evt_1"
    assert attempt.attributes["resolvedesk.status"] == "done"


def test_every_attempt_belongs_to_the_same_trace(client, work, mock, spans):
    mock.next = ["529"]
    send(client)
    assert work() == ["queued", "done"]
    [start], attempts = spans(WEBHOOK), spans("process ticket")
    assert [a.attributes["resolvedesk.attempt"] for a in attempts] == [1, 2]
    assert {a.parent.span_id for a in attempts} == {start.context.span_id}
    assert attempts[0].attributes["error.type"] == "OverloadedError"


def test_the_callback_belongs_to_it_too(client, work, spans, serving, monkeypatch):
    import shop
    shop.app.state.plan, shop.app.state.processed, shop.app.state.arrived = [], {}, 0
    web, thread, url = serving(shop.app)
    send(client)
    assert work(callback_url=f"{url}/callbacks", secret=SECRET) == ["done", "done"]
    web.should_exit = True
    thread.join()
    [callback] = spans("process callback")
    assert path(callback, spans()) == ["process callback", "process ticket", WEBHOOK]


@pytest.mark.parametrize("name", ["traceparent", "Traceparent"])
def test_a_stranger_cannot_choose_the_trace(client, work, spans, name):
    send(client, headers={name: STRANGER, "baggage": "user.id=1"}), work()
    [start] = spans(WEBHOOK)
    assert start.parent is None and f"{start.context.trace_id:032x}" != "a" * 32


def test_a_forged_event_leaves_no_id(client, spans):
    assert send(client, secret=new_secret()) == 401
    [start] = spans(WEBHOOK)
    assert "messaging.message.id" not in start.attributes and start.attributes["http.response.status_code"] == 401


def test_polling_makes_no_traces(client, spans):
    send(client)
    before = len(spans())
    assert client.get("/v1/jobs/evt_1", headers={"Authorization": "Bearer test-key"}).status_code == 200
    assert len(spans()) == before


def test_every_attempt_at_the_orders_api_has_a_span_and_its_address(spans, monkeypatch):
    monkeypatch.setattr("random.uniform", lambda low, high: 0)
    seen = []

    def answer(request):
        seen.append(request.headers.get("traceparent"))
        return httpx.Response(503 if len(seen) == 1 else 200, json={"id": "ord_0001"})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://orders") as http:
            await CRMClient(http).get_order("ord_0001")
    asyncio.run(go())
    first, second = spans("GET /orders/{order_id}")
    assert [s.attributes["http.response.status_code"] for s in (first, second)] == [503, 200]
    assert "http.request.resend_count" not in first.attributes and second.attributes["http.request.resend_count"] == 1
    assert [address[:52] for address in seen] == [f"00-{s.context.trace_id:032x}-{s.context.span_id:016x}" for s in (first, second)]


def test_the_address_does_not_push_out_the_idempotency_key(spans):
    def answer(request):
        assert request.headers["idempotency-key"] == "key-1" and "traceparent" in request.headers
        return httpx.Response(201, json={"id": "ref_1"})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://orders") as http:
            return await CRMClient(http).refund("ord_0001", 100, "key-1")
    assert asyncio.run(go()) == {"id": "ref_1"}


def test_a_job_without_a_trace_starts_one(work, jobs_db, spans):
    """Jobs from before I6, and jobs of a program without tracing."""
    jobs.accept_once(jobs_db, "evt_1", "ticket", {"ticket_id": "ticket_1", "customer_id": "cust_001", "text": "Hi"})
    assert jobs_db.execute("SELECT trace FROM jobs").fetchone()[0] is None
    assert work() == ["done"]
    assert spans("process ticket")[0].parent is None


def test_an_old_database_gets_the_column(tmp_path):
    file = str(tmp_path / "old.db")
    old = sqlite3.connect(file)
    old.executescript(jobs.SCHEMA.replace(",\n  trace       TEXT                         -- the span that made this job", ""))
    old.execute("INSERT INTO jobs (event_id, kind, payload, run_at, created) VALUES ('evt_0', 'ticket', '{}', 0, 0)")
    old.commit(), old.close()
    for _ in range(2):  # the second time, there is nothing to do
        with jobs.connect(file) as db:
            job = jobs.claim(db, 0)
    assert job.event_id == "evt_0" and job.trace is None
