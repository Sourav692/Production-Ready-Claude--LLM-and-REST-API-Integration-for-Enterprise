"""Step 5: the caller hears about the end of each job, and processes it once. Polling works without callbacks."""
import json
import os

import httpx
import pytest

import jobs
from webhook import signed_headers

SECRET = os.environ["WEBHOOK_SECRET"]  # set in conftest.py


@pytest.fixture
def shop(serving, monkeypatch):
    """The receiver of the callbacks. shop.plan says how the next ones end."""
    import shop
    state = shop.app.state
    state.plan, state.processed, state.arrived = [], {}, 0
    web, thread, url = serving(shop.app)
    state.url = f"{url}/callbacks"
    yield state
    web.should_exit = True
    thread.join()


def ticket(db, text="The app does not work."):
    jobs.accept_once(db, "evt_1", "ticket", {"ticket_id": "ticket_1", "customer_id": "cust_001", "text": text, "version": 1})


def callbacks(db) -> list[tuple]:
    return [tuple(row) for row in db.execute("SELECT status, attempts FROM jobs WHERE kind = 'callback'")]


def test_callback_brings_the_same_as_polling(work, jobs_db, shop):
    ticket(jobs_db)
    assert work(callback_url=shop.url, secret=SECRET) == ["done", "done"]
    [event] = shop.processed.values()
    assert event["type"] == "ticket.done" and event["data"] == {"ticket_id": "ticket_1", **jobs.find(jobs_db, "evt_1")}


def test_callback_failed_twice_is_processed_once(work, jobs_db, shop):
    """The first time it is refused. The second time it is processed, but the answer is lost."""
    ticket(jobs_db)
    shop.plan = ["refuse", "lose"]
    assert work(callback_url=shop.url, secret=SECRET) == ["done", "queued", "queued", "done"]
    assert shop.arrived == 3 and len(shop.processed) == 1


def test_callback_is_signed_for_the_receiver(work, jobs_db, shop):
    ticket(jobs_db)
    ends = work(callback_url=shop.url, secret="whsec_d3Jvbmc=")
    assert ends[0] == "done" and ends[-1] == "dead" and shop.processed == {}


def test_callback_never_arrives_but_polling_works(work, jobs_db):
    ticket(jobs_db)
    ends = work(callback_url="http://127.0.0.1:9/callbacks", secret=SECRET)
    assert ends == ["done"] + ["queued"] * 7 + ["dead"]
    assert jobs.find(jobs_db, "evt_1")["status"] == "done"


def test_callback_for_a_dead_job_too(work, jobs_db, shop, mock):
    ticket(jobs_db)
    mock.next = ["refusal"]
    assert work(callback_url=shop.url, secret=SECRET) == ["dead", "done"]
    [event] = shop.processed.values()
    assert event["type"] == "ticket.dead" and event["data"]["problem"]["code"] == "needs_person"


def test_callback_is_queued_with_the_result(work, jobs_db):
    """Both are saved in one transaction. If the second fails, the first must not stay."""
    ticket(jobs_db)
    job = jobs.claim(jobs_db, 60)
    with pytest.raises(TypeError):
        jobs.finish(jobs_db, job, "done", {}, {"not": object()})
    assert jobs.find(jobs_db, "evt_1")["status"] == "running" and callbacks(jobs_db) == []
    assert jobs.finish(jobs_db, job, "done", {}, {"type": "ticket.done"}) and callbacks(jobs_db) == [("queued", 0)]
    callback_id = jobs_db.execute("SELECT event_id FROM jobs WHERE kind = 'callback'").fetchone()[0]
    assert jobs.find(jobs_db, callback_id) is None  # GET /v1/jobs shows tickets only


def test_callback_not_wanted(work, jobs_db):
    ticket(jobs_db)
    assert work() == ["done"] and callbacks(jobs_db) == []


@pytest.fixture
def answering(jobs_db, monkeypatch):
    """One callback, and a receiver that always answers the same. Gives the end and the requests."""
    import asyncio

    import worker

    def run(status, **headers):
        seen = []

        def answer(request):
            seen.append(request)
            return httpx.Response(status, headers=headers)

        async def go():
            jobs.accept_once(jobs_db, "cb_1", "callback", {"type": "ticket.done"})
            async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as out:
                kit = worker.Tools(None, None, out, jobs_db, "https://shop.example/callbacks", SECRET)
                await worker.work_on(kit, jobs.claim(jobs_db, 60))
        asyncio.run(go())
        return callbacks(jobs_db)[0][0], seen
    return run


def test_callback_does_not_follow_a_redirect(answering):
    end, seen = answering(307, location="http://169.254.169.254/latest/meta-data")
    assert end == "queued" and [str(r.url) for r in seen] == ["https://shop.example/callbacks"]


def test_callback_stops_after_410_gone(answering):
    assert answering(410)[0] == "dead"


def test_callback_signs_the_bytes_that_it_sends(answering):
    [request] = answering(200)[1]
    now = float(request.headers["webhook-timestamp"])
    expected = signed_headers(SECRET, "cb_1", request.content, now)
    assert request.headers["webhook-signature"] == expected["webhook-signature"]
    assert json.loads(request.content) == {"type": "ticket.done"}


@pytest.mark.parametrize("url", ["http://169.254.169.254/", "http://shop.example/callbacks", "ftp://shop.example",
                                 "http://127.0.0.1.shop.example/", "http://127.0.0.1@169.254.169.254/", "https://", ""])
def test_callback_destination_must_be_https(url):
    from worker import check_destination
    with pytest.raises(ValueError):
        check_destination(url)


def test_callback_destination_https_or_this_computer():
    from worker import check_destination
    for url in ("https://shop.example/callbacks", "http://127.0.0.1:9004/callbacks"):
        assert check_destination(url) == url
