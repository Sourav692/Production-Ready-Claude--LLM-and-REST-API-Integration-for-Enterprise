"""Many requests at once, and what became of them.

python pressure.py orders 100              look up an order 100 times, 20 at the same time
python pressure.py orders 100 --layers 2   the same, with a second layer of retries around the first
python pressure.py orders 100 --budget     the same as the first, with the RetryBudget of the challenge
python pressure.py app 60                  ask the running app 60 questions in the same moment
python pressure.py app 1 --question "Where is ord_0021?" """
import argparse
import asyncio
import math
import logging
import os
import time
from collections import Counter

import httpx

from crm_client import CRMClient
from token_client import TokenError, orders_http


def percentile(values: list[float], share: float) -> float:
    """The value that `share` of all values do not exceed. 0.95 gives p95."""
    return sorted(values)[math.ceil(len(values) * share) - 1]


def report(took: dict[str, list[float]]) -> None:
    for what, seconds in sorted(took.items()):
        print(f"{what:>8}: {len(seconds):4}   p50 {percentile(seconds, 0.5):5.1f} s   p95 {percentile(seconds, 0.95):5.1f} s")


async def again(call, layers: int) -> None:
    """Each layer more tries everything below it three times. Do not build this: it is here to be measured."""
    if layers == 0:
        await call()
        return
    for attempt in range(3):
        try:
            return await again(call, layers - 1)
        except httpx.HTTPError:
            if attempt == 2:
                raise


async def orders(number: int, layers: int, budget: bool, at_once: int = 20) -> None:
    took, sent, slots = {}, Counter(), asyncio.Semaphore(at_once)

    async def count(_) -> None:
        sent["http"] += 1

    async with orders_http() as http:
        http.event_hooks["request"].append(count)
        retries = None
        if budget:
            from retry_budget import RetryBudget
            retries = RetryBudget()
        crm = CRMClient(http, retries=retries)

        async def one() -> None:
            async with slots:
                start, end = time.monotonic(), "ok"
                try:
                    await again(lambda: crm.get_order("ord_0001"), layers - 1)
                except (httpx.HTTPError, TokenError):
                    end = "failed"
                took.setdefault(end, []).append(time.monotonic() - start)
        await asyncio.gather(*(one() for _ in range(number)))
    report(took)
    print(f"requests sent: {sent['http']}, per lookup: {sent['http'] / number:.2f}")


async def app(number: int, question: str) -> None:
    took, last = {}, ""
    key = {"Authorization": f"Bearer {os.environ['RESOLVEDESK_KEY']}"}
    async with httpx.AsyncClient(base_url=os.getenv("RESOLVEDESK_URL", "http://127.0.0.1:9003"), headers=key,
                                 timeout=120, limits=httpx.Limits(max_connections=None)) as http:
        async def one() -> None:
            nonlocal last
            start = time.monotonic()
            r = await http.post("/v1/ask", json={"customer_id": "cust_001", "question": question})
            last = r.text
            took.setdefault(str(r.status_code), []).append(time.monotonic() - start)
        await asyncio.gather(*(one() for _ in range(number)))
    report(took)
    if number == 1:
        print(last)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["orders", "app"])
    parser.add_argument("number", type=int)
    parser.add_argument("--layers", type=int, default=1)
    parser.add_argument("--budget", action="store_true")
    parser.add_argument("--question", default="Where is ord_0001?")
    args = parser.parse_args()
    logging.getLogger("resolvedesk.orders").setLevel(logging.CRITICAL)  # one line per attempt is too much here
    asyncio.run(orders(args.number, args.layers, args.budget) if args.what == "orders" else app(args.number, args.question))
