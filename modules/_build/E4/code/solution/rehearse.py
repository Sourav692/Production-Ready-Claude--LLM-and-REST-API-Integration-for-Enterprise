"""Send the tickets of golden.jsonl through both shops, with the release file of today. Costs nothing: it uses the mock.

JOBS_DB=rehearsal.db python rehearse.py

It plays the customers and also the colleagues, who correct every wrong label. In real life they correct only some.
It does the triage and the shadow run of the worker, and nothing else: no refunds, no replies."""
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

import httpx
from anthropic import AsyncAnthropic

import feedback
import gateway
import jobs
import release
import spend
import worker
from evals import claude
from first_call import log
from tenants import TENANTS, Tenant
from triage import TriageError, triage


async def one(tools: worker.Tools, shop: str, case: dict) -> None:
    job = jobs.Job(f"evt_{case['id']}", "ticket", {"ticket_id": "ticket_1", "customer_id": "cust_001", "text": case["text"]}, 1, "")
    jobs.accept_once(tools.db, job.event_id, job.kind, job.payload)
    prompt = release.choose(shop, case["text"])
    try:
        feedback.keep(tools.db, job.event_id, prompt, await triage(tools.claude, case["text"], prompt))
    except TriageError:
        return  # a person takes this ticket
    await worker.shadow(tools, job)
    feedback.correct(tools.db, job.event_id, {name: case[name] for name in feedback.LABELS})


async def main(cases: list[dict]) -> None:
    slots = asyncio.Semaphore(5)

    async def in_turn(*args):
        async with slots:
            await one(*args)

    async with AsyncAnthropic() as client, httpx.AsyncClient() as local:
        with spend.connect(":memory:") as money:
            for shop in TENANTS:
                gate = gateway.Gateway(client, local, money, Tenant(shop, frozenset({"claude"}), 5.00))
                with jobs.connect(tenant=shop) as db:
                    tools = worker.Tools(gate, None, None, db)
                    await asyncio.gather(*(in_turn(tools, shop, case) for case in cases))
    feedback.main([])


if __name__ == "__main__":
    if "JOBS_DB" not in os.environ:
        sys.exit("Set JOBS_DB to a file for the rehearsal, such as rehearsal.db. The default holds the real tickets.")
    os.environ.pop("RUN_LIVE", None)  # never real money
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.ERROR)
    golden = Path(__file__).with_name("golden.jsonl").read_text(encoding="utf-8")
    with claude() as url:
        os.environ["ANTHROPIC_BASE_URL"] = url
        asyncio.run(main([json.loads(line) for line in golden.splitlines()]))
