"""Ask every model of the route the same questions, before you need the fallback.

python drill.py

A fallback that nobody uses is often broken on the day it is needed. The tickets are invented, so every provider may
see them. In module E4, a real evaluation takes the place of this short list."""
import asyncio
import logging
import sys
import time

import gateway
from first_call import log
from tenants import Tenant
from triage import TriageError, triage

TICKETS = {  # the ticket: category and priority, chosen by a person
    "Order ord_0001 was charged twice. Please refund one payment.": ("billing", 2),
    "I forgot my password and cannot log in.": ("account", 2),
    "Where can I find the invoice for my last order?": ("billing", 3),
    "Do you also sell gift cards?": ("other", 4),
}


async def drill(gate: gateway.Gateway) -> list[tuple]:
    rows = []
    for model in gate.route:
        only = gateway.Gateway(gate.client, gate.local, gate.db, gate.tenant, route=(model,))
        right, start, failures = 0, time.monotonic(), set()
        before = spent(gate, model)
        for text, wanted in TICKETS.items():
            try:
                labels = await triage(only, text, model=model)
                right += (labels.category.value, labels.priority) == wanted
            except (*gateway.FAILURES, TriageError) as e:
                failures.add(gateway.why(e))
        dollars = (spent(gate, model) - before) / len(TICKETS)
        rows.append((model, right, dollars, (time.monotonic() - start) / len(TICKETS), failures))
    return rows


def spent(gate: gateway.Gateway, model: str) -> float:
    return gate.db.execute("SELECT coalesce(sum(dollars), 0) FROM spend WHERE tenant = ? AND model = ?",
                           (gate.tenant.name, model)).fetchone()[0]


async def main() -> int:
    async with gateway.connect() as gate:
        gate.tenant = Tenant("drill", frozenset({"claude", "ollama"}), 0.50)
        rows = await drill(gate)
    for model, right, dollars, seconds, failures in rows:
        print(f"{model:<20} right {right} of {len(TICKETS)}  ${dollars:.6f} and {seconds:.1f} s for each ticket"
              + (f"  FAILED: {', '.join(sorted(failures))}" if failures else ""))
    return 1 if any(failures for *_, failures in rows) else 0


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.ERROR)
    sys.exit(asyncio.run(main()))
