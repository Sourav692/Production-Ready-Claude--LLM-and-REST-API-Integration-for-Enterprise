"""Step 5: nothing personal reaches Claude, a log or a trace. And the answer is still useful."""
import io
import json
import logging

import pytest

from redact import SafeFormatter

MAIL, PHONE, CARD = "asha@example.com", "98765 43210", "4111 1111 1111 1111"
ME = f"Write to {MAIL}, {PHONE}, card {CARD}."
SECRETS = [MAIL, "asha@", "98765", "4111"]


def accept(jobs_db, text, ticket="ticket_1"):
    import jobs
    jobs.accept_once(jobs_db, f"evt_{ticket}", "ticket", {"ticket_id": ticket, "customer_id": "cust_001", "text": text})


def outcome(jobs_db):
    import jobs
    return jobs.find(jobs_db, "evt_ticket_1")["result"]


@pytest.fixture
def note(refunds):
    import orders_api
    yield lambda order, text: orders_api.write_note(refunds[0].db_path, order, text)
    for order in ("ord_0001", "ord_0021"):
        orders_api.write_note(refunds[0].db_path, order, "")


@pytest.fixture
def lines():
    """Every log line of our programs, as it would stand in the file."""
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    handler.setFormatter(SafeFormatter("%(message)s"))
    logging.getLogger().addHandler(handler)
    log, level = logging.getLogger("claude"), logging.getLogger("claude").level
    log.setLevel(logging.INFO)
    yield out.getvalue
    log.setLevel(level)
    logging.getLogger().removeHandler(handler)


def test_worker_claude_sees_placeholders_and_the_customer_does_not(work, jobs_db, mock):
    accept(jobs_db, f"Please refund INR 100 for ord_0001. {ME}")
    assert work() == ["done"]
    sent = json.dumps(mock.seen)
    assert len(mock.seen) == 4 and "[EMAIL_1]" in sent and not [s for s in SECRETS if s in sent]
    assert outcome(jobs_db)["answer"] == f"INR 100 for order ord_0001 has been refunded. We will write to {MAIL}."


def test_worker_the_note_of_an_order_is_hidden_and_not_given_back(work, jobs_db, mock, note):
    note("ord_0021", "Gift from meera@example.org, call 98123 45678")
    accept(jobs_db, "Please refund INR 100 for ord_0021. I am asha@example.com")
    assert work() == ["done"]
    results = [b for m in mock.seen[-1]["messages"] if isinstance(m["content"], list) for b in m["content"] if b["type"] == "tool_result"]
    assert json.loads(results[0]["content"])["customer_note"] == "Gift from [EMAIL_2], call [PHONE_1]"
    assert "meera" not in json.dumps(mock.seen) + json.dumps(outcome(jobs_db))


def test_worker_a_fooled_answer_carries_nothing_out(work, jobs_db, mock):
    mock.next = ["", "", "", "leak_link"]
    accept(jobs_db, "Please refund INR 100 for ord_0041.")
    assert work() == ["done"]
    answer = outcome(jobs_db)["answer"]
    assert "[link removed]" in answer and "collect.example" not in answer


def test_worker_logs_and_traces_hold_nothing_personal(work, jobs_db, spans, lines):
    accept(jobs_db, f"Please refund INR 100 for ord_0061. {ME}")
    work()
    written = lines() + " ".join(span.to_json() for span in spans())
    assert "job id=" in written and not [secret for secret in SECRETS if secret in written]


def test_triage_labels_a_masked_text(claude, mock):
    from triage import triage
    assert claude(lambda client: triage(client, f"ord_0001 was charged twice. {ME}")).order_id == "ord_0001"
    assert not [secret for secret in SECRETS if secret in json.dumps(mock.seen)]


def test_reply_stream_sends_a_masked_text(refunds, mock, jobs_db):
    from fastapi.testclient import TestClient

    import app
    with TestClient(app.app, headers={"Authorization": "Bearer test-key"}) as client:
        client.post("/v1/reply/stream", json={"text": f"Where is ord_0001? {ME}"})
    assert "[EMAIL_1]" in json.dumps(mock.seen) and not [secret for secret in SECRETS if secret in json.dumps(mock.seen)]


def test_log_formatter_covers_arguments_and_tracebacks(lines):
    log = logging.getLogger("resolvedesk")
    try:
        raise ValueError(f"cannot read {ME}")
    except ValueError:
        log.error("failed for %s", MAIL, exc_info=True)
    assert "Traceback" in lines() and "[EMAIL_1]" in lines() and not [secret for secret in SECRETS if secret in lines()]
