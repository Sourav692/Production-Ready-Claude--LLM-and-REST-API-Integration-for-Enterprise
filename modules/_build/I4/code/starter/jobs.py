"""A queue in SQLite. A job is stored before we say that we have it, and it stays until its end is stored.

python jobs.py                look at the queue
python jobs.py retry ID       put a dead job back into the queue. "all" for every dead job
python jobs.py tidy           delete jobs that ended more than 30 days ago"""
import json
import os
import sqlite3
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

KEEP_SECONDS = 30 * 86_400  # longer than any sender repeats an event

# [schema]
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  event_id    TEXT PRIMARY KEY,            -- the same event cannot get in twice
  kind        TEXT NOT NULL,               -- ticket: work for Claude. callback: tell the caller
  payload     TEXT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'dead')),
  attempts    INTEGER NOT NULL DEFAULT 0,
  run_at      REAL NOT NULL,               -- not before this time
  lease       TEXT,                        -- who works on it
  lease_until REAL,                        -- after this time, somebody else may take it
  outcome     TEXT,                        -- the result, or the problem
  created     REAL NOT NULL,
  finished    REAL
);
CREATE INDEX IF NOT EXISTS jobs_next ON jobs (status, run_at);
"""


@contextmanager
def connect(path: str | None = None) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(path or os.getenv("JOBS_DB", "jobs.db"), timeout=5)  # wait for other writers
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        yield db
    finally:
        db.close()
# [/schema]


# [accept]
INSERT = """INSERT INTO jobs (event_id, kind, payload, run_at, created) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (event_id) DO NOTHING"""


def accept_once(db: sqlite3.Connection, event_id: str, kind: str, payload: dict, now: float | None = None) -> bool:
    """True for a new event. One insert both finds duplicates and queues the job."""
    # TODO step 2: run INSERT in a transaction (with db:). rowcount says whether a row was added.
    return False
# [/accept]


# [claim]
@dataclass(frozen=True)
class Job:
    event_id: str
    kind: str
    payload: dict
    attempts: int  # with this one
    lease: str


# TODO step 3: one UPDATE that finds the next job and marks it as running. It adds 1 to attempts and sets lease and
# lease_until. Next is: queued and run_at has come, or running and lease_until is over. The smallest run_at first.
CLAIM = """UPDATE jobs SET status = 'running', attempts = attempts + 1, lease = :lease, lease_until = :until
           WHERE event_id = (SELECT event_id FROM jobs WHERE :now IS NULL)
           RETURNING event_id, kind, payload, attempts, lease"""


def claim(db: sqlite3.Connection, lease_seconds: float, now: float | None = None) -> Job | None:
    """Take the next job. One statement finds it and marks it, so two workers cannot take the same."""
    now = time.time() if now is None else now
    with db:
        rows = db.execute(CLAIM, {"lease": uuid.uuid4().hex, "now": now, "until": now + lease_seconds}).fetchall()
    return Job(**{**rows[0], "payload": json.loads(rows[0]["payload"])}) if rows else None
# [/claim]


# [finish]
def finish(db: sqlite3.Connection, job: Job, status: str, outcome: dict, callback: dict | None = None,
           now: float | None = None) -> bool:
    """The end of a job: done or dead. False if the lease was lost, and then nothing is changed."""
    # TODO step 3: set status, outcome and finished, and clear the lease, but only WHERE the lease is still ours.
    # TODO step 5: in the same transaction, INSERT a job of the kind "callback" with an ID of its own, if callback is
    # given and the first statement has changed a row.
    return False


def try_later(db: sqlite3.Connection, job: Job, problem: dict, run_at: float) -> bool:
    with db:
        return db.execute("UPDATE jobs SET status = 'queued', outcome = ?, run_at = ?, lease = NULL WHERE event_id = ? "
                          "AND lease = ?", (json.dumps(problem), run_at, job.event_id, job.lease)).rowcount == 1
# [/finish]


# [look]
def view(event_id: str, status: str, outcome: dict | None) -> dict:
    """What a caller may see. The same for polling and for the callback."""
    return {"id": event_id, "status": status, "result": outcome if status == "done" else None,
            "problem": outcome if status == "dead" else None}


def find(db: sqlite3.Connection, event_id: str) -> dict | None:
    row = db.execute("SELECT status, outcome FROM jobs WHERE event_id = ? AND kind = 'ticket'", (event_id,)).fetchone()
    return row and view(event_id, row["status"], json.loads(row["outcome"] or "null"))


def retry(db: sqlite3.Connection, event_id: str) -> int:
    """For a person who has repaired the cause. Gives the number of jobs."""
    with db:
        return db.execute("UPDATE jobs SET status = 'queued', attempts = 0, run_at = ?, finished = NULL "
                          "WHERE status = 'dead' AND ? IN (event_id, 'all')", (time.time(), event_id)).rowcount


def tidy(db: sqlite3.Connection, now: float | None = None) -> int:
    """Payloads hold personal data. With the job, we also forget that we know this event."""
    now = time.time() if now is None else now
    with db:
        return db.execute("DELETE FROM jobs WHERE status IN ('done', 'dead') AND finished < ?",
                          (now - KEEP_SECONDS,)).rowcount
# [/look]


def main(args: list[str]) -> None:
    with connect() as db:
        match args:
            case ["retry", event_id]:
                print(f"{retry(db, event_id)} back in the queue")
            case ["tidy"]:
                print(f"{tidy(db)} deleted")
            case []:
                for row in db.execute("SELECT kind, status, count(*) AS n, min(created) AS oldest FROM jobs "
                                      "GROUP BY kind, status ORDER BY kind DESC, status"):
                    age = f"   oldest {time.time() - row['oldest']:.0f} s" if row["status"] in ("queued", "running") else ""
                    print(f"{row['kind']:<9} {row['status']:<8} {row['n']:>4}{age}")
                for row in db.execute("SELECT event_id, attempts, outcome FROM jobs WHERE status = 'dead'"):
                    print(f"dead: {row['event_id']} attempts={row['attempts']} {row['outcome']}")
            case _:
                sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
