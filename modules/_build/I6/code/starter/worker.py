"""Works on the jobs in the queue. A program of its own: start it next to the app, stop it whenever you like.

python worker.py

Settings: CALLBACK_URL (none: no callbacks) with CALLBACK_SECRET, LEASE_SECONDS, RETRY_SECONDS, JOBS_DB."""
import asyncio
import json
import logging
import os
import random
import sqlite3
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx
from anthropic import AsyncAnthropic
from opentelemetry.trace import SpanKind

import jobs
from app import FAILURES, MAX_CALLS, Problem, Ticket, classify
from crm_client import CRMClient
from first_call import log
from jobs import Job
from refund_tools import resolve
from reliability import Allowance, allowance, count_http, guard_claude
from ticket_state import is_closed
from token_client import orders_http
from tracing import failed, note, span, start_tracing
from triage import Category, triage
from webhook import signed_headers

# [numbers]
LEASE_SECONDS = float(os.getenv("LEASE_SECONDS", 120))
JOB_SECONDS = LEASE_SECONDS * 0.75  # our work is over before anybody else may take the job
RETRY_SECONDS = float(os.getenv("RETRY_SECONDS", 60))  # the pause doubles after every attempt
MOST = {"ticket": 5, "callback": 8}  # attempts. The pauses add up to at most 15 minutes, and 2 hours
AT_WORK = 4  # jobs at the same time. The app needs the limits of the Claude API too
# [/numbers]


class Unsure(Exception):
    """A refund may have been paid. To run the job again is safe, and shows what happened."""


class GaveUp(Exception):
    """The worker died in every attempt. Perhaps this job kills it."""


@dataclass
class Tools:
    """What a worker needs for its work."""
    claude: AsyncAnthropic
    orders: CRMClient
    http: httpx.AsyncClient  # for callbacks
    db: sqlite3.Connection
    callback_url: str | None = None
    secret: str = ""


# [ticket]
async def work_on_ticket(tools: Tools, job: Job) -> dict:
    """May run more than once. Every step is either only reading, or carries a key that makes it happen once."""
    ticket = Ticket.model_validate(job.payload)
    if is_closed(tools.db, ticket.ticket_id):
        return {"triage": None, "answer": None}
    labels = await triage(tools.claude, ticket.text)
    answer = None
    if labels.category is Category.billing and labels.order_id and not labels.needs_human:
        run = await resolve(tools.claude, tools.orders, ticket.customer_id, ticket.ticket_id, ticket.text)
        if run.unsure:
            raise Unsure
        answer = run.text
    return {"triage": labels.model_dump(mode="json"), "answer": answer}
# [/ticket]


# [callback]
def check_destination(url: str) -> str:
    """The address comes from our settings, never from a request. http is only for this computer."""
    parts = urlsplit(url)
    if not (parts.scheme == "https" and parts.hostname or parts.scheme == "http" and parts.hostname == "127.0.0.1"):
        raise ValueError("CALLBACK_URL must start with https://")
    return url


async def send_callback(tools: Tools, job: Job) -> dict:
    body = json.dumps(job.payload).encode()  # sign these bytes and send these bytes
    response = await tools.http.post(tools.callback_url, content=body, timeout=15, follow_redirects=False,
                                     headers=signed_headers(tools.secret, job.event_id, body))
    response.raise_for_status()  # a redirect is a failure too
    return {"status": response.status_code}


def news(job: Job, status: str, outcome: dict) -> dict:
    return {"type": f"ticket.{status}", "timestamp": datetime.now(UTC).isoformat(),
            "data": {"ticket_id": job.payload.get("ticket_id"), **jobs.view(job.event_id, status, outcome)}}
# [/callback]


# [problem]
def problem_of(job: Job, e: Exception) -> Problem:
    """retry decides: later again, or to the dead jobs, where a person looks."""
    if isinstance(e, GaveUp):
        return Problem(code="our_fault", retry=False)
    if job.kind == "callback":
        gone = getattr(getattr(e, "response", None), "status_code", None) == 410  # "never send me this again"
        return Problem(code="busy", retry=not gone)
    if isinstance(e, Unsure):
        return Problem(code="needs_person", retry=True)
    if isinstance(e, FAILURES):
        return classify(e)[1]
    return Problem(code="our_fault", retry=True)  # a bug, or something new. It must not stop the other jobs
# [/problem]


# [work_on]
WORK = {"ticket": work_on_ticket, "callback": send_callback}


async def work_on(tools: Tools, job: Job) -> None:
    """One attempt, in the trace of the request that made the job."""
    with span(f"process {job.kind}", {"messaging.system": "sqlite", "messaging.operation.name": "process",
                                      "messaging.message.id": job.event_id, "resolvedesk.attempt": job.attempts},
              SpanKind.CONSUMER):  # TODO step 5: go on with the trace that is stored in the job
        await one_attempt(tools, job)


async def one_attempt(tools: Tools, job: Job) -> None:
    """Whatever happens, the job is done, queued again or dead afterwards."""
    allowance.set(mine := Allowance(MAX_CALLS))
    wait = 0.0
    try:
        if job.attempts > MOST[job.kind]:
            raise GaveUp
        async with asyncio.timeout(JOB_SECONDS):
            status, outcome = "done", await WORK[job.kind](tools, job)
    except Exception as e:  # not CancelledError: then the lease runs out, and another worker takes the job
        problem = problem_of(job, e)
        failed(type(e).__name__)
        log.error("job failed id=%s attempt=%d code=%s cause=%s", job.event_id, job.attempts, problem.code, type(e).__name__)
        status, outcome = "dead", problem.model_dump()
        if problem.retry and job.attempts < MOST[job.kind]:
            status, wait = "queued", RETRY_SECONDS * 2 ** (job.attempts - 1) * random.uniform(0.5, 1)
    note({"resolvedesk.status": status})
    if status == "queued":
        kept = jobs.try_later(tools.db, job, outcome, time.time() + wait)
    else:
        tell = job.kind == "ticket" and tools.callback_url
        kept = jobs.finish(tools.db, job, status, outcome, news(job, status, outcome) if tell else None)
    log.info("job id=%s kind=%s attempt=%d status=%s calls=%d%s", job.event_id, job.kind, job.attempts, status,
             mine.used, "" if kept else " LEASE LOST, nothing saved")
# [/work_on]


# [main]
async def keep_working(tools: Tools) -> None:
    while True:
        if job := jobs.claim(tools.db, LEASE_SECONDS):
            await work_on(tools, job)
        else:
            await asyncio.sleep(0.5)


async def main() -> None:
    url = os.getenv("CALLBACK_URL")
    secret = os.environ["CALLBACK_SECRET"] if url else ""
    async with (AsyncAnthropic(timeout=60, max_retries=2, middleware=[guard_claude]) as claude,
                orders_http() as http, httpx.AsyncClient() as out):
        http.event_hooks["request"].append(count_http)
        with jobs.connect() as db:
            jobs.tidy(db)
            tools = Tools(claude, CRMClient(http), out, db, url and check_destination(url), secret)
            log.info("worker started. Claude: %s, callbacks: %s", claude.base_url, url or "none")
            async with asyncio.TaskGroup() as group:
                for _ in range(AT_WORK):
                    group.create_task(keep_working(tools))


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.INFO)
    start_tracing("worker")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit("Stopped. Jobs that were running start again when their lease ends.")
# [/main]
