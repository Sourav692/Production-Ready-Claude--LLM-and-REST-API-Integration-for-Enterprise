"""Triage all sample tickets and compare the labels with the ones a person chose."""
import asyncio
import json
import logging
import sys
from pathlib import Path

import anthropic
from anthropic import AsyncAnthropic

from first_call import log
from repair import STATS
from triage import TriageError, triage

LABELS = ("category", "priority", "needs_human")


async def main(path: Path) -> None:
    tickets = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    five_at_once = asyncio.Semaphore(5)

    async with AsyncAnthropic(timeout=120, max_retries=2) as client:
        log.info("sending to %s", client.base_url)

        async def one(ticket: dict):
            async with five_at_once:
                try:
                    return await triage(client, ticket["text"])
                except (TriageError, anthropic.APIError) as e:
                    return e

        results = await asyncio.gather(*map(one, tickets))

    same = usable = 0
    for ticket, result in zip(tickets, results):
        if isinstance(result, Exception):
            print(f"{ticket['id']:>2}  to a person: {result}")
            continue
        usable += 1
        got = result.model_dump(mode="json")
        wrong = [f"{name}={got[name]} expected {ticket[name]}" for name in LABELS if got[name] != ticket[name]]
        same += not wrong
        print(f"{ticket['id']:>2}  {got['category']:<9} {got['priority']}  {'; '.join(wrong) or 'as expected'}")
    print(f"\nusable: {usable} of {len(tickets)}, all labels as expected: {same}")
    print(" ".join(f"{name}={STATS[name]}" for name in ("first_try", "repaired", "gave_up", "stopped", "calls")))
    print(f"cost=${STATS['dollars']:.6f} of which repairs=${STATS['extra_dollars']:.6f}")


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.WARNING)  # INFO shows a line for each call
    asyncio.run(main(Path(sys.argv[1] if len(sys.argv) > 1 else "tickets.jsonl")))
