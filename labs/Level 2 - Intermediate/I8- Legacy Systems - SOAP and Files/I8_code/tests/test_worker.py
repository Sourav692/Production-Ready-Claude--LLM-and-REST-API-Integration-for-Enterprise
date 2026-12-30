"""Step 4: no job is lost, no job blocks the others, and money moves once."""
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from anthropic import AsyncAnthropic

import jobs
from crm_client import CRMClient

REFUND = "Please refund INR 100 for {}."


def ticket(db, text, event_id="evt_1", ticket_id="ticket_1", customer="cust_001"):
    data = {"ticket_id": ticket_id, "customer_id": customer, "text": text, "version": 1}
    assert jobs.accept_once(db, event_id, "ticket", data)


def paid(refunds, order: str) -> list[int]:
    with sqlite3.connect(refunds[0].db_path) as db:
        return [amount for (amount,) in db.execute("SELECT amount FROM refunds WHERE order_id = ?", (order,))]


@pytest.mark.parametrize("text, category", [("The app does not work.", "technical"),
                                            ("I want to talk to a person about a refund for ord_0141.", "billing")])
def test_worker_labels_a_ticket(work, jobs_db, mock, text, category):
    ticket(jobs_db, text)
    assert work() == ["done"]
    result = jobs.find(jobs_db, "evt_1")["result"]
    assert result["triage"]["category"] == category and result["answer"] is None
    assert not any(body.get("tools") for body in mock.seen)  # needs_human: the agent does not start


def test_worker_pays_a_small_refund(work, jobs_db, refunds):
    ticket(jobs_db, REFUND.format("ord_0001"))
    assert work() == ["done"] and paid(refunds, "ord_0001") == [100]
    assert "INR 100" in jobs.find(jobs_db, "evt_1")["result"]["answer"]


def test_worker_uses_the_customer_of_the_ticket(work, jobs_db, refunds):
    ticket(jobs_db, REFUND.format("ord_0021"), customer="cust_002")
    assert work() == ["done"] and paid(refunds, "ord_0021") == []


def test_worker_two_events_for_one_ticket_are_one_refund(work, jobs_db, refunds):
    for event_id in ("evt_1", "evt_2"):
        ticket(jobs_db, REFUND.format("ord_0041"), event_id)
    assert work() == ["done", "done"] and paid(refunds, "ord_0041") == [100]


def test_worker_died_after_the_refund(work, jobs_db, refunds, monkeypatch):
    """The first worker pays and is gone before it can save anything."""
    ticket(jobs_db, REFUND.format("ord_0061"))
    with monkeypatch.context() as m:
        m.setattr(jobs, "finish", lambda *_: False)
        assert work(most=1) == ["running"]
    assert paid(refunds, "ord_0061") == [100]
    jobs_db.execute("UPDATE jobs SET lease_until = 0")
    jobs_db.commit()
    assert work() == ["done"] and paid(refunds, "ord_0061") == [100]


def test_worker_tries_again_after_a_busy_claude(work, jobs_db, mock):
    ticket(jobs_db, "The app does not work.")
    mock.next = ["529"] * 2
    assert work() == ["queued", "queued", "done"]


def test_worker_gives_up_after_five_attempts(work, jobs_db, mock):
    ticket(jobs_db, "The app does not work.")
    mock.next = ["529"] * 9
    assert work() == ["queued"] * 4 + ["dead"]
    assert jobs.find(jobs_db, "evt_1")["problem"] == {"type": "error", "code": "busy", "retry": True}


def test_worker_waits_longer_each_time(work, jobs_db, mock, monkeypatch):
    import worker
    monkeypatch.setattr(worker, "RETRY_SECONDS", 1000)
    monkeypatch.setattr(worker.random, "uniform", lambda low, high: high)
    ticket(jobs_db, "The app does not work.")
    mock.next, waits = ["529"] * 3, []
    for _ in range(3):
        assert work() == ["queued"]
        waits.append(round(jobs_db.execute("SELECT run_at FROM jobs").fetchone()[0] - time.time(), -1))
        jobs_db.execute("UPDATE jobs SET run_at = 0")
        jobs_db.commit()
    assert waits == [1000, 2000, 4000]


def test_worker_a_refusal_goes_to_a_person_at_once(work, jobs_db, mock):
    ticket(jobs_db, "The app does not work.")
    mock.next = ["refusal"]
    assert work() == ["dead"] and jobs.find(jobs_db, "evt_1")["problem"]["code"] == "needs_person"


def test_worker_one_broken_job_does_not_stop_the_others(work, jobs_db, monkeypatch):
    import worker
    monkeypatch.setitem(worker.MOST, "ticket", 2)
    jobs.accept_once(jobs_db, "evt_0", "ticket", {"nonsense": 1}, now=1)
    ticket(jobs_db, "The app does not work.")
    assert sorted(work()) == ["dead", "done", "queued"] and jobs.find(jobs_db, "evt_1")["status"] == "done"


def test_worker_does_not_start_a_job_that_killed_every_worker(work, jobs_db, mock):
    ticket(jobs_db, "The app does not work.")
    jobs_db.execute("UPDATE jobs SET status = 'running', attempts = 5, lease = 'x', lease_until = 0")
    jobs_db.commit()
    assert work() == ["dead"] and mock.seen == []


def test_worker_an_unsure_refund_is_checked_by_a_second_run(work, jobs_db, refunds, monkeypatch):
    real, calls = CRMClient.refund, []

    async def answer_lost(self, *args):
        refund = await real(self, *args)
        calls.append(refund["id"])
        if len(calls) == 1:
            raise httpx.ReadTimeout("the money has moved, but we did not hear it")
        return refund
    monkeypatch.setattr(CRMClient, "refund", answer_lost)
    ticket(jobs_db, REFUND.format("ord_0081"))
    assert work() == ["queued", "done"]
    assert calls[0] == calls[1] and paid(refunds, "ord_0081") == [100]


def test_worker_deadline_is_shorter_than_the_lease(work, jobs_db, mock, monkeypatch):
    import worker
    assert worker.JOB_SECONDS < worker.LEASE_SECONDS
    monkeypatch.setattr(worker, "JOB_SECONDS", 0.2)
    mock.delay = 1
    ticket(jobs_db, "The app does not work.")
    start = time.monotonic()
    assert work(most=1) == ["queued"] and time.monotonic() - start < 0.9


def test_worker_counts_its_calls(work, jobs_db, monkeypatch, caplog):
    import worker
    from reliability import guard_claude
    monkeypatch.setattr(worker, "MAX_CALLS", 1)
    original = AsyncAnthropic.__init__
    monkeypatch.setattr(AsyncAnthropic, "__init__", lambda self, **o: original(self, middleware=[guard_claude], **o))
    ticket(jobs_db, REFUND.format("ord_0101"))
    assert work() == ["dead"] and jobs.find(jobs_db, "evt_1")["problem"]["code"] == "needs_person"


def test_worker_killed_as_a_process(refunds, jobs_db, mock, server):
    """The real program, stopped in the middle without a chance to tidy up."""
    import worker
    code = ("import asyncio, functools, worker;"  # the address of the Orders API is fixed, and the test has its own
            f"worker.orders_http = functools.partial(worker.orders_http, {refunds[1]!r}); asyncio.run(worker.main())")
    env = os.environ | {"LEASE_SECONDS": "2", "RETRY_SECONDS": "0", "PYTHONPATH": str(Path(worker.__file__).parent)}

    def start():
        return subprocess.Popen([sys.executable, "-c", code], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def wait_for(status, seconds=20):
        end = time.monotonic() + seconds
        while jobs.find(jobs_db, "evt_1")["status"] != status:
            assert time.monotonic() < end, jobs.find(jobs_db, "evt_1")
            time.sleep(0.02)
    mock.delay = 0.3
    ticket(jobs_db, REFUND.format("ord_0121"))
    first = start()
    try:
        wait_for("running")
        first.kill()
        first.wait()
        assert jobs.find(jobs_db, "evt_1")["status"] == "running"
        mock.delay = 0
        second = start()
        try:
            wait_for("done")
        finally:
            second.kill()
            second.wait()
    finally:
        first.kill()
        mock.delay = 0
    assert paid(refunds, "ord_0121") == [100]
    assert jobs_db.execute("SELECT attempts FROM jobs").fetchone()[0] == 2
