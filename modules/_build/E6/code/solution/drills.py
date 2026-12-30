"""Breaks ResolveDesk on purpose, five times, and writes down what happened.

python drills.py            all five, about 90 seconds
python drills.py outage     only one: outage, slow, webhook, crash or rollback

Each drill starts all programs in a new folder, so stop run_all.py first. The proof goes to the folder evidence.
Everything talks to mocks. In the drill outage, time runs 30 times as fast."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as Seen

import httpx

import feedback
import jobs
import show_trace
import worker
from agent import TOOL_SECONDS
from stack import FIXED, HERE, SECRET, Stack
from webhook import signed_headers

APP, CLAUDE = "http://127.0.0.1:9003", FIXED["ANTHROPIC_BASE_URL"]
MODELS = ["claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"]
FAST = 30  # in the drill "outage", one second stands for 30
GUARD_EVERY = 120  # seconds. In production, a timer starts guard.py this often
EVIDENCE = Path("evidence")


# [claims]
# Each drill has to prove two things: that the fault really happened, and that the promise was kept.
def outage(seen: Seen) -> dict[str, bool]:
    return {"the fault happened: Claude refused calls": seen.refused > 0,
            "every webhook was accepted": seen.accepted == seen.sent,
            "every ticket is done, and none is dead": seen.done == seen.sent and seen.dead == 0,
            "the shortest possible pauses are longer than the outage": seen.patience >= seen.outage}


def slow(seen: Seen) -> dict[str, bool]:
    return {"the fault happened: lookups failed": seen.failed_lookups > 0,
            "each ticket about an order stopped at the deadline": seen.longest_work <= seen.deadline,
            "webhooks were answered within a second": seen.slowest_webhook < 1,
            "no other ticket waited longer than one deadline": seen.others_waited <= seen.deadline}


def webhook(seen: Seen) -> dict[str, bool]:
    return {"the fault happened: the same event came again and again": seen.sent > 1,
            "every delivery was accepted": seen.accepted == seen.sent,
            "only one of them was new": seen.new == 1,
            "one job and one refund": seen.jobs == 1 and seen.refunds == 1}


def crash(seen: Seen) -> dict[str, bool]:
    return {"the fault happened: the money was gone, and we had not noted it": seen.paid_at_death == 1 and seen.noted != "paid",
            "a second worker finished the job": seen.status == "done" and seen.attempts == 2,
            "one refund": seen.refunds == 1}


def rollback(seen: Seen) -> dict[str, bool]:
    return {"the fault happened: tickets got the bad version": seen.bad_before > 0,
            "the guard went back": seen.decision.startswith("rollback"),
            "after that, new tickets came, and none got the bad version": seen.tickets_after > 0 and seen.bad_after == 0,
            "less than 5 minutes, with the wait for the timer": GUARD_EVERY + seen.seconds < 300}
# [/claims]


# [tools]
def send(ticket: int, text: str, event: str | None = None) -> tuple[bool, bool, float]:
    """One webhook. Was it accepted, was it new, and how many seconds did the answer take?"""
    event = event or f"evt_ticket_{ticket}"
    body = json.dumps({"type": "ticket.created", "data": {
        "ticket_id": f"ticket_{ticket}", "customer_id": "cust_001", "text": text, "version": 1}}).encode()
    start = time.monotonic()
    r = httpx.post(f"{APP}/v1/webhooks/tickets", content=body, headers=signed_headers(SECRET, event, body), timeout=10)
    return r.status_code == 202, r.is_success and r.json()["new"], time.monotonic() - start


def rows(stack: Stack) -> list[sqlite3.Row]:
    with jobs.connect(stack.env["JOBS_DB"], "demo_shop") as db:
        return db.execute("SELECT * FROM jobs WHERE kind = 'ticket' ORDER BY created").fetchall()


def wait_until(ready, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ready():
            return True
        time.sleep(0.02)
    return False


def ended(stack: Stack) -> bool:
    return all(row["finished"] for row in rows(stack))


def money(stack: Stack, order: str) -> int:
    """How many refunds does the Orders API have for this order? We look into its own database, not at what it says."""
    with sqlite3.connect(stack.env["ORDERS_DB"], timeout=5) as db:
        try:
            return db.execute("SELECT count(*) FROM refunds WHERE order_id = ?", (order,)).fetchone()[0]
        except sqlite3.OperationalError:  # nobody has asked for an order yet, so there is no table
            return 0


def spans(stack: Stack, name: str) -> list[show_trace.Span]:
    return [s for s in show_trace.load(stack.env["TRACE_DIR"]) if s.name == name]
# [/tools]


# [run]
def run_outage(stack: Stack) -> Seen:
    httpx.post(f"{CLAUDE}/mock/down", json=MODELS)
    began = time.time()
    sent = [send(100 + n, f"The app shows error {n}.") for n in range(20)]
    time.sleep(worker.SURVIVE / FAST - (time.time() - began))
    httpx.post(f"{CLAUDE}/mock/down", json=[])
    back = time.time()
    wait_until(lambda: ended(stack), 60)
    found = rows(stack)
    states = [row["status"] for row in found]
    scale = 60 / worker.RETRY_SECONDS  # the promise is about production, where the first pause is 60 seconds
    return Seen(sent=20, accepted=sum(ok for ok, _, _ in sent), done=states.count("done"), dead=states.count("dead"),
                refused=sum(s.failed for s in spans(stack, "POST /v1/messages")), outage=worker.SURVIVE,
                patience=round(worker.patience("ticket") * scale),
                minutes_to_catch_up=round((max(row["finished"] or 0 for row in found) - back) * FAST / 60, 1))


def run_slow(stack: Stack) -> Seen:
    sent = [send(200 + n, "Where is ord_0001?") for n in range(12)]
    time.sleep(0.5)
    sent += [send(300 + n, f"The app shows error {n}.") for n in range(8)]
    wait_until(lambda: ended(stack), 90)
    work = [s.end - s.start for s in spans(stack, "process ticket")]
    others = [row for row in rows(stack) if row["event_id"].startswith("evt_ticket_3")]
    return Seen(deadline=TOOL_SECONDS + 5, failed_lookups=sum(s.failed for s in spans(stack, "execute_tool get_order")),
                longest_work=round(max(work), 1), slowest_webhook=round(max(seconds for _, _, seconds in sent), 3),
                others_waited=round(max(row["finished"] - row["created"] for row in others), 1))


def run_webhook(stack: Stack) -> Seen:
    with ThreadPoolExecutor(20) as pool:  # 20 at a time
        sent = list(pool.map(lambda _: send(401, "Please refund INR 100 for ord_0021."), range(100)))
    wait_until(lambda: ended(stack), 20)
    return Seen(sent=100, accepted=sum(ok for ok, _, _ in sent), new=sum(new for _, new, _ in sent),
                jobs=len(rows(stack)), refunds=money(stack, "ord_0021"))


def run_crash(stack: Stack) -> Seen:
    send(501, "Please refund INR 100 for ord_0041.")
    wait_until(lambda: money(stack, "ord_0041"), 20)  # the Orders API has paid, and its answer gets lost
    stack.programs["worker"].kill()  # like a power cut: no cleanup, no goodbye
    stack.programs["worker"].wait()
    paid = money(stack, "ord_0041")
    with jobs.connect(stack.env["JOBS_DB"], "demo_shop") as db:
        noted = db.execute("SELECT status FROM refunds").fetchone()["status"]
    stack.start("worker")
    wait_until(lambda: ended(stack), 40)
    job = rows(stack)[0]
    return Seen(paid_at_death=paid, noted=noted, attempts=job["attempts"], status=job["status"],
                refunds=money(stack, "ord_0041"), answer=json.loads(job["outcome"]).get("answer"))


def run_rollback(stack: Stack) -> Seen:
    """v2 plays the bad version, and this program plays the colleagues who correct two of its labels."""
    Path(stack.env["RELEASE_FILE"]).write_text('{"stable": "v1", "candidate": "v2", "percent": 100}', encoding="utf-8")
    for n in range(5):
        send(600 + n, f"The app shows error {n}.")
    wait_until(lambda: ended(stack), 20)
    with jobs.connect(stack.env["JOBS_DB"], "demo_shop") as db:
        for n in range(2):
            feedback.correct(db, f"evt_ticket_{600 + n}", {"needs_human": True})
    start = time.monotonic()
    said = subprocess.run([sys.executable, "guard.py"], cwd=HERE, env=stack.env, capture_output=True, text=True).stdout.strip()
    for n in range(5):
        send(610 + n, f"The app shows error {n}.")
    seconds = time.monotonic() - start
    wait_until(lambda: ended(stack), 20)
    with jobs.connect(stack.env["JOBS_DB"], "demo_shop") as db:
        got = {row["event_id"]: row["version"] for row in db.execute("SELECT event_id, version FROM labels")}
    old = {event for event in got if event < "evt_ticket_610"}
    return Seen(bad_before=sum(got[e] == "v2" for e in old), decision=said, seconds=round(seconds, 1),
                bad_after=sum(got[e] == "v2" for e in got.keys() - old), tickets_after=len(got.keys() - old))
# [/run]


# drill: how to run it, what must be true, the settings, and the ticket whose trace is the proof
DRILLS = {
    "outage": (run_outage, outage, {"RETRY_SECONDS": str(60 / FAST), "BREAKER_SECONDS": str(30 / FAST)}, "evt_ticket_100"),
    "slow": (run_slow, slow, {"ORDERS_SLOW_RATE": "1", "ORDERS_SLOW_SECONDS": "30", "LEASE_SECONDS": "60"}, "evt_ticket_200"),
    "webhook": (run_webhook, webhook, {}, "evt_ticket_401"),
    "crash": (run_crash, crash, {"ORDERS_LOSE_REFUNDS": "1", "LEASE_SECONDS": "8"}, "evt_ticket_501"),
    "rollback": (run_rollback, rollback, {}, "evt_ticket_610"),
}


def report(name: str, seen: Seen, claims: dict[str, bool]) -> str:
    lines = [f"{name}: {'KEPT' if all(claims.values()) else 'BROKEN'}"]
    lines += [f"  {'yes' if ok else 'NO ':<4}{claim}" for claim, ok in claims.items()]
    return "\n".join([*lines, "  " + ", ".join(f"{key}={value}" for key, value in vars(seen).items())])


def trace_of(stack: Stack, event: str) -> str:
    everything = show_trace.load(stack.env["TRACE_DIR"])
    trace = next((s.trace for s in everything if event in s.facts.values()), None)
    return "\n".join(show_trace.tree([s for s in everything if s.trace == trace])) if trace else "no trace"


def main(names: list[str]) -> int:
    if unknown := set(names) - DRILLS.keys():
        sys.exit(f"There is no drill {', '.join(unknown)}.\n{__doc__}")
    EVIDENCE.mkdir(exist_ok=True)
    kept = True
    for name in names or DRILLS:
        run, check, settings, event = DRILLS[name]
        with Stack(tempfile.mkdtemp(prefix=f"drill_{name}_"), **settings) as stack:
            seen = run(stack)
            claims = check(seen)
            text = report(name, seen, claims)
            proof = trace_of(stack, event)
        print(text, flush=True)
        when = datetime.now(UTC).isoformat(timespec="seconds")
        (EVIDENCE / f"{name}.txt").write_text(
            f"{when}, against mocks\n{text}\n\ntrace of {event}: start, seconds, what\n{proof}\n", encoding="utf-8")
        kept = kept and all(claims.values())
    return 0 if kept else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
