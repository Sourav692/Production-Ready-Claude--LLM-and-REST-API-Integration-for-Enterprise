"""Step 7: the app and the worker go through the gateway."""
import asyncio

import httpx2
import pytest

import jobs
import tenants

SONNET, OPUS = "claude-sonnet-5-6", "claude-opus-5-6"
TICKET = "Order ord_0001 was charged twice."


@pytest.fixture
def app(monkeypatch, tmp_path, ollama):
    """Starts the app with these settings and runs work with it."""
    def run(work, **settings):
        for name, value in {"SPEND_DB": str(tmp_path / "spend.db"), "OLLAMA_URL": ollama.url, **settings}.items():
            monkeypatch.setenv(name, value)
        import app as module

        async def go():
            async with module.lifespan(module.app), httpx2.AsyncClient(
                    transport=httpx2.ASGITransport(module.app), base_url="http://app",
                    headers={"Authorization": "Bearer test-key"}) as http:
                return await work(http, module.app.state.claude)
        return asyncio.run(go())
    return run


async def send(http, _):
    return await http.post("/v1/triage", json={"text": TICKET})


def test_app_answers_while_the_first_model_is_down(app, mock):
    mock.down = {SONNET}
    response = app(send)
    assert response.status_code == 200 and response.json()["category"] == "billing"


def test_app_repeats_once_for_a_hiccup(app, mock, spans):
    mock.next = ["529"]
    assert app(send).status_code == 200
    assert [body["model"] for body in mock.seen] == [SONNET, SONNET]
    attempts = [span for span in spans("POST /v1/messages") if span.kind.name == "CLIENT"]  # the mock records some too
    assert len(attempts) == 2  # guard_claude counts and shows every attempt


def test_app_an_approved_shop_gets_an_answer_without_claude(app, mock, ollama):
    mock.down = {SONNET, OPUS}
    assert app(send, TENANT="second_shop").status_code == 200 and len(ollama.seen) == 1


def test_app_a_shop_without_approval_is_told_to_come_back(app, mock, ollama):
    mock.down = {SONNET, OPUS}
    response = app(send)
    assert (response.status_code, response.json()["code"]) == (503, "busy") and ollama.seen == []


def test_app_says_busy_when_every_breaker_is_open(app, mock):
    async def many(http, gate):
        for breaker in gate.breakers.values():
            for _ in range(5):
                breaker.record(False)
        return await send(http, gate)
    response = app(many)
    assert (response.status_code, response.json()["code"]) == (503, "busy") and mock.seen == []


def test_app_a_spent_budget_needs_a_person(app, mock, monkeypatch):
    monkeypatch.setitem(tenants.TENANTS, "demo_shop", tenants.Tenant("demo_shop", frozenset({"claude"}), 0.001))
    response = app(send)
    assert (response.status_code, response.json()) == (502, {"type": "error", "code": "needs_person", "retry": False})
    assert mock.seen == []


def test_app_does_not_start_for_an_unknown_shop(app):
    with pytest.raises(KeyError):
        app(send, TENANT="somebody")


def test_a_request_cannot_choose_the_shop(app, mock, ollama):
    mock.down = {SONNET, OPUS}

    async def lie(http, _):
        return await http.post("/v1/triage", json={"text": TICKET, "tenant": "second_shop"}, headers={"TENANT": "second_shop"})
    assert app(lie).status_code == 503 and ollama.seen == []


@pytest.fixture
def worker_runs(refunds, jobs_db, mock, ollama, monkeypatch, tmp_path):
    """One attempt for each job, with the real gateway of the worker. Gives the status of each."""
    import gateway
    import worker
    from crm_client import CRMClient
    from token_client import orders_http

    def run(tenant):
        for name, value in {"SPEND_DB": str(tmp_path / "spend.db"), "OLLAMA_URL": ollama.url, "TENANT": tenant}.items():
            monkeypatch.setenv(name, value)

        async def go():
            async with gateway.connect() as claude, orders_http(refunds[1]) as http:
                kit = worker.Tools(claude, CRMClient(http), None, jobs_db)
                await worker.work_on(kit, jobs.claim(jobs_db, 60))
        asyncio.run(go())
        return jobs_db.execute("SELECT status FROM jobs").fetchone()[0]
    ticket = {"ticket_id": "ticket_1", "customer_id": "cust_001", "text": "The app does not work.", "version": 1}
    assert jobs.accept_once(jobs_db, "evt_1", "ticket", ticket)
    return run


def test_worker_one_shop_is_served_and_the_other_one_waits(worker_runs, mock, ollama):
    mock.down = {SONNET, OPUS}
    assert worker_runs("demo_shop") == "queued" and ollama.seen == []


def test_worker_an_approved_shop_does_not_wait(worker_runs, mock, ollama):
    mock.down = {SONNET, OPUS}
    assert worker_runs("second_shop") == "done" and len(ollama.seen) == 1


def test_worker_a_spent_budget_is_not_tried_again(worker_runs, mock, monkeypatch):
    monkeypatch.setitem(tenants.TENANTS, "demo_shop", tenants.Tenant("demo_shop", frozenset({"claude"}), 0.001))
    assert worker_runs("demo_shop") == "dead" and mock.seen == []


def test_a_refund_key_names_the_shop(monkeypatch):
    import subprocess
    import sys
    from pathlib import Path
    code = "import refund_job; print(refund_job.TENANT)"
    out = subprocess.run([sys.executable, "-c", code], cwd=Path(tenants.__file__).parent, capture_output=True, text=True,
                         env={**__import__("os").environ, "TENANT": "second_shop"})
    assert out.stdout.strip() == "second_shop"


def test_drill_shows_the_weaker_model(through):
    from drill import drill
    rows = {model: (right, failures) for model, right, _, _, failures in through(drill)}
    assert rows == {SONNET: (4, set()), OPUS: (4, set()), "ollama/gemma4:e2b": (1, set())}
