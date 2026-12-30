"""Step 2: only real events get in, each one gets in once, and only stored events are confirmed."""
import json
import os
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from webhook import new_secret, signature, signed_headers, verify

SECRET = os.environ["WEBHOOK_SECRET"]  # set in conftest.py
BODY = b'{"type": "ticket.created"}'
TICKET = {"ticket_id": "ticket_1", "customer_id": "cust_001", "text": "Where is ord_0001?"}


@pytest.fixture
def client(jobs_db):
    import app
    app.hooks.state.secret, app.app.state.key = SECRET, b"test-key"
    return TestClient(app.app, raise_server_exceptions=False)  # without the lifespan: no other server is needed


def post(client, event_id="evt_1", type="ticket.created", secret=SECRET, headers=None, **changes):
    body = json.dumps({"type": type, "data": TICKET | changes}, separators=(",", ":")).encode()
    return client.post("/v1/webhooks/tickets", content=body, headers=signed_headers(secret, event_id, body) | (headers or {}))


def rows(db) -> list[tuple]:
    return [tuple(row) for row in db.execute("SELECT event_id, status, attempts FROM jobs ORDER BY event_id")]


def test_signature_is_the_one_of_the_standard():
    """The value was made with the library standardwebhooks."""
    assert signature("whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw", "evt_test_1", "1700000000",
                     BODY.replace(b" ", b"")) == "v1,LeyrRomihLmcDPo7etM8/FhQZa+EXN4qmsiynyfXKMI="


def test_verify_accepts_our_own_headers():
    assert verify(SECRET, signed_headers(SECRET, "evt_1", BODY), BODY) is True


@pytest.mark.parametrize("change", [{"webhook-id": "evt_2"}, {"webhook-timestamp": str(int(time.time()) - 1)},
                                    {"webhook-signature": "v1,AAAA"}, {"webhook-signature": ""}])
def test_verify_covers_every_header(change):
    assert verify(SECRET, signed_headers(SECRET, "evt_1", BODY) | change, BODY) is False


def test_verify_uses_the_raw_body():
    headers = signed_headers(SECRET, "evt_1", b'{"a":1}')
    assert verify(SECRET, headers, b'{"a": 1}') is False  # the same JSON, other bytes


def test_verify_refuses_another_secret():
    assert verify(SECRET, signed_headers(new_secret(), "evt_1", BODY), BODY) is False


@pytest.mark.parametrize("age, fine", [(299, True), (301, False), (-299, True), (-301, False)])
def test_verify_refuses_old_deliveries(age, fine):
    assert verify(SECRET, signed_headers(SECRET, "evt_1", BODY, now=10_000 - age), BODY, now=10_000) is fine


@pytest.mark.parametrize("timestamp", ["", "soon", "-5", "1.5", "²", "9" * 5000])
def test_verify_survives_strange_timestamps(timestamp):
    headers = {"webhook-id": "evt_1", "webhook-timestamp": timestamp,
               "webhook-signature": signature(SECRET, "evt_1", timestamp, BODY)}
    assert verify(SECRET, headers, BODY) is False


def test_verify_refuses_an_id_with_a_dot():
    now = str(int(time.time()))  # evt.1 and 23 would give the same signed bytes as evt and 1.23
    headers = {"webhook-id": "evt.1", "webhook-timestamp": now, "webhook-signature": signature(SECRET, "evt.1", now, BODY)}
    assert verify(SECRET, headers, BODY) is False and verify(SECRET, {}, BODY) is False


def test_verify_accepts_one_good_signature_of_several():
    headers = signed_headers(SECRET, "evt_1", BODY)
    headers["webhook-signature"] = "v1,AAAA é v2a,BBBB " + headers["webhook-signature"]
    assert verify(SECRET, headers, BODY) is True


def test_webhook_five_identical_events_make_one_job(client, jobs_db):
    answers = [post(client) for _ in range(5)]
    assert [r.status_code for r in answers] == [202] * 5
    assert [r.json()["new"] for r in answers] == [True, False, False, False, False]
    assert rows(jobs_db) == [("evt_1", "queued", 0)]


def test_webhook_a_forged_event_is_not_stored(client, jobs_db):
    assert post(client, secret=new_secret()).status_code == 401
    assert client.post("/v1/webhooks/tickets", content=BODY).status_code == 401 and rows(jobs_db) == []


def test_webhook_does_not_need_our_key_but_jobs_do(client):
    assert post(client).status_code == 202
    assert client.get("/v1/jobs/evt_1").status_code == 401
    assert client.post("/v1/triage", json={"text": "Hello"}).status_code == 401


def test_webhook_says_no_if_the_job_cannot_be_stored(client, jobs_db, monkeypatch):
    monkeypatch.setenv("JOBS_DB", "/no/such/folder/jobs.db")
    assert post(client).status_code == 500  # the sender will try again


@pytest.mark.parametrize("change", [{"customer_id": "me"}, {"ticket_id": "1"}, {"text": None}])
def test_webhook_refuses_a_ticket_that_it_does_not_understand(client, jobs_db, change):
    assert post(client, **change).status_code == 400 and rows(jobs_db) == []


def test_webhook_confirms_types_that_it_does_not_need(client, jobs_db):
    r = post(client, type="ticket.printed")
    assert (r.status_code, r.json()["new"]) == (202, None) and rows(jobs_db) == []


def test_accept_does_not_hide_a_broken_row(jobs_db):
    from jobs import accept_once
    with pytest.raises(sqlite3.IntegrityError):  # INSERT OR IGNORE would call it a duplicate
        accept_once(jobs_db, "evt_1", None, {})


def test_job_can_be_seen_by_the_caller(client):
    post(client)
    r = client.get("/v1/jobs/evt_1", headers={"Authorization": "Bearer test-key"})
    assert r.json() == {"id": "evt_1", "status": "queued", "result": None, "problem": None}
    assert r.headers["retry-after"] == "2"
    assert client.get("/v1/jobs/evt_9", headers={"Authorization": "Bearer test-key"}).status_code == 404
