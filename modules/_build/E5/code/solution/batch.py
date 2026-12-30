"""Many tickets through the Message Batches API: half the price, and the answers come later.

python batch.py send old_tickets.jsonl   ask one ticket as a test, then hand in the rest
python batch.py look                     how far is it?
python batch.py collect                  fetch the answers that are ready, and sort them
python batch.py again                    hand in what expired or failed on the server
python batch.py again broken             the same for another state, after you have fixed the cause
python batch.py list person              the tickets in one state, with the reason
python batch.py score golden.jsonl       marks, if these were the tickets of an eval

Everything is in batch.db. Each command may be stopped and started again."""
import argparse
import asyncio
import json
import logging
import os
import re
import sqlite3
import sys
import time
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import anthropic
from anthropic import transform_schema
from anthropic.types import Message

import evals
import gateway
import release
import spend
from first_call import BATCH, ClaudeStopped, cost, finished, log, request, text_of
from gateway import Gateway
from prompts import PROMPTS, Prompt
from redact import Redactor
from repair import check
from tenants import current, file_of
from triage import rules

NIGHT_DOLLARS = 15.00  # for one shop and one day, apart from the money for its live tickets
MAX_TOKENS = 2048  # we reserve money for this many. 4096 would double the reservation
MOST = 10_000  # tickets in one batch. The API allows 100,000 requests or 256 MB
TRIES = 3

# [schema]
SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
  number    INTEGER PRIMARY KEY,
  batch_id  TEXT UNIQUE,             -- from the API. NULL: we wanted to send it, and do not know what happened
  created   REAL NOT NULL,
  tickets   INTEGER NOT NULL,
  prompt    TEXT NOT NULL,           -- the version, such as v2
  spend_row INTEGER NOT NULL,        -- the reservation in spend.db
  dollars   REAL                     -- NULL until the answers are here
);
CREATE TABLE IF NOT EXISTS tickets (
  id     TEXT PRIMARY KEY,           -- also the custom_id
  text   TEXT NOT NULL,              -- without personal data
  state  TEXT NOT NULL DEFAULT 'new',
  batch  INTEGER REFERENCES batches,
  tries  INTEGER NOT NULL DEFAULT 0,
  result TEXT,                       -- the labels as JSON
  why    TEXT
);"""
# new       not handed in yet
# sent      in a batch
# done      has labels
# again     expired or failed on the server: the same request may work
# broken    the request itself is wrong: fix the program first
# person    Claude gave nothing that we can use
# canceled  somebody has stopped the batch
# [/schema]


class NotAllowed(Exception):
    """The contract of this shop forbids it. Nothing was sent."""


@contextmanager
def connect(path: str | None = None) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(path or file_of(os.getenv("BATCH_DB", "batch.db"), current().name), timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        yield db
    finally:
        db.close()


# [load]
def load(db: sqlite3.Connection, path: Path) -> int:
    """Take the tickets in. Loading the same file twice changes nothing."""
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = [str(case["id"]) for case in cases]
    if wrong := [name for name in ids if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name)]:
        raise ValueError(f"{len(wrong)} IDs cannot be a custom_id")  # an email address is not one, and that is good
    if len(set(ids)) < len(ids):
        raise ValueError("two tickets have the same id")
    with db:
        return db.executemany("INSERT INTO tickets (id, text) VALUES (?, ?) ON CONFLICT DO NOTHING", [
            (name, Redactor().redact(case["text"])) for name, case in zip(ids, cases)]).rowcount
# [/load]


# [params]
def params(prompt: Prompt, text: str, geo: str) -> dict:
    """The same body that POST /v1/messages gets from triage.py."""
    body = request([{"role": "user", "content": f"<ticket>\n{text}\n</ticket>"}], system=prompt.text, max_tokens=MAX_TOKENS,
                   effort=prompt.effort, model=prompt.model,
                   output_format={"type": "json_schema", "schema": transform_schema(prompt.output)})
    return body if geo == "global" else {**body, "inference_geo": geo}
# [/params]


# [sort]
def read(msg: Message, prompt: Prompt, text: str) -> tuple[str, str | None, str | None]:
    """state, labels, reason. "succeeded" only means that Claude has answered. The answer can still be useless."""
    msg._request_id = None  # the SDK sets it only for a single request
    try:
        answer = text_of(finished(msg))
    except ClaudeStopped as e:
        return ("again" if e.reason == "schema_enforcement_failed" else "person"), None, e.reason
    labels, problems = check(answer, prompt.output, lambda found: rules(found, text))
    return ("person", None, "; ".join(problems)) if problems else ("done", labels.model_dump_json(), None)


PASSING = {"api_error", "overloaded_error", "rate_limit_error", "timeout_error"}


def sort(result, prompt: Prompt, text: str) -> tuple[str, str | None, str | None]:
    """Each of the four ends needs another answer."""
    match result.type:
        case "succeeded":
            return read(result.message, prompt, text)
        case "expired":
            return "again", None, "expired"  # 24 hours were not enough. Nobody has read it, and it costs nothing
        case "errored":
            kind = result.error.error.type
            return ("again" if kind in PASSING else "broken"), None, kind
        case _:
            return "canceled", None, result.type
# [/sort]


# [hand_in]
async def hand_in(gate: Gateway, db: sqlite3.Connection, prompt: Prompt, states: tuple[str, ...]) -> int:
    """One batch with tickets in these states. Gives their number."""
    allowed(gate, prompt)
    rows = db.execute(f"SELECT id, text FROM tickets WHERE state IN ({','.join('?' * len(states))}) ORDER BY rowid LIMIT ?",
                      (*states, MOST)).fetchall()
    if not rows:
        return 0
    requests = [{"custom_id": row["id"], "params": params(prompt, row["text"], gate.tenant.geo)} for row in rows]
    most = BATCH * sum(gateway.most(prompt.model, one["params"]) for one in requests)
    money = spend.reserve(gate.db, f"{gate.tenant.name}:batch", prompt.model, most, NIGHT_DOLLARS)
    with db:  # first write down what we are going to do
        number = db.execute("INSERT INTO batches (created, tickets, prompt, spend_row) VALUES (?, ?, ?, ?)",
                            (time.time(), len(rows), prompt.version, money)).lastrowid
        db.executemany("UPDATE tickets SET state = 'sent', batch = ?, tries = tries + 1 WHERE id = ?",
                       [(number, row["id"]) for row in rows])
    careful = gate.client.with_options(max_retries=0, timeout=600)  # a repeated create makes a second batch
    try:
        made = await careful.messages.batches.create(requests=requests)
    except anthropic.APIStatusError as e:
        if e.status_code < 500:  # a clear no: there is no batch
            undo(gate, db, number)
        raise
    with db:
        db.execute("UPDATE batches SET batch_id = ? WHERE number = ?", (made.id, number))
    print(f"batch {made.id}: {len(rows)} tickets, triage@{prompt.version}, at most ${most:.2f}")
    return len(rows)


def allowed(gate: Gateway, prompt: Prompt) -> None:
    """A batch is stored for up to 29 days. Zero data retention does not cover it."""
    if reason := "batches are stored" if gate.tenant.zero_retention else gate.tenant.refuses(prompt.model):
        raise NotAllowed(f"{gate.tenant.name}: {reason}")


def undo(gate: Gateway, db: sqlite3.Connection, number: int) -> None:
    row = db.execute("SELECT spend_row FROM batches WHERE number = ?", (number,)).fetchone()
    spend.settle(gate.db, row["spend_row"], 0)
    with db:
        db.execute("UPDATE tickets SET state = 'new', batch = NULL, tries = tries - 1 WHERE batch = ?", (number,))
        db.execute("DELETE FROM batches WHERE number = ?", (number,))
# [/hand_in]


# [find_lost]
async def find_lost(gate: Gateway, db: sqlite3.Connection, patience: float = 120) -> None:
    """We have sent a batch and never heard its ID. Does it exist? The API can list its batches."""
    for lost in db.execute("SELECT * FROM batches WHERE batch_id IS NULL").fetchall():
        known = {row["batch_id"] for row in db.execute("SELECT batch_id FROM batches")}
        found = []
        async for batch in gate.client.messages.batches.list(limit=100):  # the newest first
            if batch.created_at.timestamp() < lost["created"] - 60:
                break
            if batch.id not in known and sum(batch.request_counts.model_dump().values()) == lost["tickets"]:
                found.append(batch.id)
        if len(found) == 1:
            with db:
                db.execute("UPDATE batches SET batch_id = ? WHERE number = ?", (found[0], lost["number"]))
            print(f"found the lost batch {found[0]}")
        elif found:
            raise LookupError(f"which one is ours? {found}")  # a person looks into the Console
        elif time.time() - lost["created"] > patience:
            undo(gate, db, lost["number"])
            print(f"a batch with {lost['tickets']} tickets never arrived. They are new again")
        else:
            raise LookupError("a batch is missing. Try again in two minutes")
# [/find_lost]


# [collect]
async def collect(gate: Gateway, db: sqlite3.Connection) -> int:
    """Fetch what is ready. Gives the number of batches that are still running."""
    running = 0
    for batch in db.execute("SELECT * FROM batches WHERE dollars IS NULL AND batch_id IS NOT NULL").fetchall():
        now = await gate.client.messages.batches.retrieve(batch["batch_id"])
        if now.processing_status != "ended":
            running += 1
            print(f"{now.id}: {now.processing_status}, {now.request_counts.processing} tickets")
            continue
        prompt = PROMPTS[("triage", batch["prompt"])]  # the version that was asked, not the one of today
        waiting = {row["id"]: row for row in db.execute(
            "SELECT id, text, tries FROM tickets WHERE batch = ? AND state = 'sent'", (batch["number"],))}
        ends, dollars, strangers = [], 0.0, 0
        async for one in await gate.client.messages.batches.results(now.id):  # in any order
            ticket = waiting.pop(one.custom_id, None)
            if ticket is None:
                strangers += 1
                continue
            state, labels, why = sort(one.result, prompt, ticket["text"])
            if state == "again" and ticket["tries"] >= TRIES:
                state = "person"
            if one.result.type == "succeeded":  # the other three are free. A useless answer is not
                dollars += cost(one.result.message.model, one.result.message.usage)
            ends.append((state, labels, why, ticket["id"]))
        ends += [("again", None, "no result", name) for name in waiting]
        with db:  # all or nothing. After a crash, we read the results once more
            db.executemany("UPDATE tickets SET state = ?, result = ?, why = ? WHERE id = ?", ends)
            db.execute("UPDATE batches SET dollars = ? WHERE number = ?", (dollars, batch["number"]))
        spend.settle(gate.db, batch["spend_row"], dollars)
        if strangers:
            log.error("batch %s has %d results that are not ours", now.id, strangers)
        print(f"{now.id}: {dict(Counter(end[0] for end in ends))}, ${dollars:.4f}, at the normal price ${dollars / BATCH:.4f}")
    return running
# [/collect]


# [send]
async def send(gate: Gateway, db: sqlite3.Connection, prompt: Prompt, path: Path) -> None:
    allowed(gate, prompt)
    print(f"{load(db, path)} new tickets")
    first = db.execute("SELECT id, text FROM tickets WHERE state = 'new' ORDER BY rowid LIMIT 1").fetchone()
    if first is None:
        return
    # A batch checks its params only while it runs. One normal call shows a mistake now, and not 1,000 times tomorrow
    msg = await gate.create(**params(prompt, first["text"], gate.tenant.geo))
    with db:
        db.execute("UPDATE tickets SET state = ?, result = ?, why = ? WHERE id = ?",
                   (*read(msg, prompt, first["text"]), first["id"]))
    print(f"test with {first['id']}: ok")
    while await hand_in(gate, db, prompt, ("new",)):
        pass
# [/send]


# [score]
def score(db: sqlite3.Connection, path: Path) -> int:
    """evals.py with answers from a batch."""
    cases = evals.read(path, list(PROMPTS.values()))
    rows = {row["id"]: row for row in db.execute("SELECT * FROM tickets")}
    if open_ := [case["id"] for case in cases if case["id"] not in rows or rows[case["id"]]["state"] not in ("done", "person")]:
        raise evals.NoResult(f"{len(open_)} tickets have no final answer")
    answers = [evals.Answer(case, json.loads(rows[case["id"]]["result"] or "null"), 0) for case in cases]
    evals.show(answers, db.execute("SELECT sum(dollars) FROM batches").fetchone()[0])
    problems = evals.gate(answers)
    print("\nPASSED" if not problems else "\nBLOCKED\n" + "\n".join(f"- {problem}" for problem in problems))
    return int(bool(problems))
# [/score]


def show(db: sqlite3.Connection) -> None:
    for state, n in db.execute("SELECT state, count(*) FROM tickets GROUP BY state ORDER BY count(*) DESC, state"):
        print(f"{state:<9} {n:>6}")


async def main(args: argparse.Namespace) -> int:
    with connect() as db:
        if args.command == "list":
            for row in db.execute("SELECT id, why FROM tickets WHERE state = ? ORDER BY rowid", (args.what,)):
                print(row["id"], row["why"] or "")
            return 0
        if args.command == "score":
            return score(db, Path(args.what))
        prompt = PROMPTS[("triage", args.version)]
        async with gateway.connect() as gate:
            await find_lost(gate, db)
            if args.command == "send":
                await send(gate, db, prompt, Path(args.what))
            elif args.command == "again":
                while await hand_in(gate, db, prompt, (args.what or "again",)):
                    pass
            else:
                await collect(gate, db) if args.command == "collect" else await look(gate, db)
        show(db)
    return 0


async def look(gate: Gateway, db: sqlite3.Connection) -> None:
    for (name,) in db.execute("SELECT batch_id FROM batches WHERE dollars IS NULL").fetchall():
        batch = await gate.client.messages.batches.retrieve(name)
        print(f"{name}: {batch.processing_status}, expires {batch.expires_at:%d %b %H:%M} UTC")


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.ERROR)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["send", "look", "collect", "again", "list", "score"])
    parser.add_argument("what", nargs="?", help="a file for send and score, a state for list")
    parser.add_argument("--version", default=release.read().stable, choices=[v for name, v in PROMPTS if name == "triage"])
    args = parser.parse_args()
    if args.what is None and args.command in ("send", "list", "score"):
        parser.error("send and score need a file, list needs a state")
    if args.command == "again" and args.what not in (None, "again", "broken", "canceled"):
        parser.error("only again, broken and canceled can be handed in again")
    try:
        sys.exit(asyncio.run(main(args)))
    except (NotAllowed, LookupError, ValueError, evals.NoResult, FileNotFoundError, spend.OverBudget) as e:
        sys.exit(f"Stopped: {e}")
    except gateway.FAILURES as e:
        if 400 <= getattr(e, "status_code", 500) < 500:
            sys.exit(f"Stopped: {e.status_code} {e.message}")  # a clear no
        sys.exit(f"Stopped: {type(e).__name__}. Perhaps it worked, perhaps not. Find out with: python batch.py look")
