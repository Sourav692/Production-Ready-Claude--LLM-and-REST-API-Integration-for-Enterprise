"""Step 3: a job belongs to one worker for some time, and it ends only once."""
from concurrent.futures import ThreadPoolExecutor

import pytest

import jobs
from jobs import accept_once, claim, finish, try_later

LABELS = {"triage": None, "answer": None}


@pytest.fixture
def db(jobs_db):
    accept_once(jobs_db, "evt_1", "ticket", {"n": 1}, now=100)
    return jobs_db


def row(db, event_id="evt_1") -> tuple:
    return tuple(db.execute("SELECT status, attempts FROM jobs WHERE event_id = ?", (event_id,)).fetchone())


def test_claim_gives_a_job_to_one_worker(db):
    job = claim(db, 60, now=100)
    assert (job.event_id, job.kind, job.payload, job.attempts) == ("evt_1", "ticket", {"n": 1}, 1)
    with jobs.connect() as other:
        assert claim(other, 60, now=101) is None
    assert row(db) == ("running", 1)


def test_claim_oldest_first(db):
    accept_once(db, "evt_0", "ticket", {}, now=101)
    accept_once(db, "evt_2", "ticket", {}, now=99)
    assert claim(db, 10, now=99).event_id == "evt_2"  # its worker dies
    assert [claim(db, 60, now=200).event_id for _ in range(3)] == ["evt_2", "evt_1", "evt_0"]


def test_claim_takes_the_job_of_a_dead_worker(db):
    first = claim(db, 60, now=100)
    assert claim(db, 60, now=159) is None
    second = claim(db, 60, now=160)
    assert (second.event_id, second.attempts) == ("evt_1", 2) and second.lease != first.lease


def test_claim_leaves_finished_jobs_alone(db):
    finish(db, claim(db, 60, now=100), "done", LABELS, now=110)
    assert claim(db, 60, now=10_000) is None


def test_finish_needs_the_lease(db):
    slow = claim(db, 60, now=100)
    fast = claim(db, 60, now=200)
    assert finish(db, slow, "done", LABELS, {"late": True}) is False
    assert try_later(db, slow, {}, 0) is False and row(db) == ("running", 2)
    assert finish(db, fast, "done", LABELS, now=210) is True
    assert finish(db, fast, "done", LABELS, now=211) is False
    assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 1  # no callback from the slow one


def test_finish_keeps_result_and_problem_apart(db):
    finish(db, claim(db, 60, now=100), "done", LABELS)
    assert jobs.find(db, "evt_1") == {"id": "evt_1", "status": "done", "result": LABELS, "problem": None}
    accept_once(db, "evt_2", "ticket", {}, now=100)
    finish(db, claim(db, 60, now=100), "dead", {"code": "busy"})
    assert jobs.find(db, "evt_2") == {"id": "evt_2", "status": "dead", "result": None, "problem": {"code": "busy"}}


def test_try_later_waits(db):
    assert try_later(db, claim(db, 60, now=100), {"code": "busy"}, run_at=130) is True
    assert jobs.find(db, "evt_1")["problem"] is None  # not the end, so the caller does not see it
    assert claim(db, 60, now=129) is None and claim(db, 60, now=130).attempts == 2


def test_dead_jobs_can_be_started_again(db):
    finish(db, claim(db, 60, now=100), "dead", {})
    assert jobs.retry(db, "evt_9") == 0 and jobs.retry(db, "all") == 1 and row(db) == ("queued", 0)
    assert claim(db, 60).attempts == 1


def test_tidy_deletes_only_old_ends(db):
    accept_once(db, "evt_2", "ticket", {}, now=100)
    finish(db, claim(db, 60, now=100), "done", LABELS, now=100)
    assert jobs.tidy(db, now=100 + jobs.KEEP_SECONDS) == 0
    assert jobs.tidy(db, now=101 + jobs.KEEP_SECONDS) == 1 and jobs.find(db, "evt_2")["status"] == "queued"


def test_claim_many_workers_never_share_a_job(jobs_db):
    for n in range(100):
        accept_once(jobs_db, f"evt_{n}", "ticket", {}, now=100)

    def work(_) -> list[str]:
        mine = []
        with jobs.connect() as db:
            while job := claim(db, 60, now=100):
                mine.append(job.event_id)
        return mine
    with ThreadPoolExecutor(8) as pool:
        taken = [event_id for mine in pool.map(work, range(8)) for event_id in mine]
    assert len(taken) == len(set(taken)) == 100
