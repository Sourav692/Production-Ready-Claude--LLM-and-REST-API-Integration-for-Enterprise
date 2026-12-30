"""Real load: replies are requested at a fixed speed, whether the earlier ones are ready or not.

python ramp.py 2 5 10          2 requests each second for 10 seconds, then 5, then 10
python ramp.py 5 --seconds 20

Start "python run_all.py" first. Behind the app is a mock, so this measures OUR program and nothing of the Claude API."""
import argparse
import asyncio
import json
import os
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

from capacity import Load
from measure import line

URL = os.getenv("RESOLVEDESK_URL", "http://127.0.0.1:9003")


@dataclass
class Result:
    first: float | None  # seconds until the customer sees the first words
    total: float  # seconds until the end, whatever it was
    end: str  # done, a status such as 503, or the name of an exception


# [fire]
async def fire(rate: float, seconds: float, one: Callable[[], Awaitable[tuple[float | None, str]]]) -> tuple[list[Result], float]:
    """Request number n starts at n / rate. Gives the results, and how many were in flight on average in the second half.
    one() gives the clock at the first words, and how it ended."""
    clock = asyncio.get_running_loop().time
    start, inside, counted = clock(), 0, []

    async def at(planned: float) -> Result:
        nonlocal inside
        await asyncio.sleep(planned - clock())
        inside += 1
        try:
            first, end = await one()
        finally:
            inside -= 1
        # from the planned time: if we are late ourselves, the customer has waited all the same
        return Result(first and first - planned, clock() - planned, end)

    async def count() -> None:
        while True:
            await asyncio.sleep(0.05)
            if seconds / 2 < clock() - start < seconds:  # at the start and at the end, there is less to count
                counted.append(inside)

    counter = asyncio.create_task(count())
    results = await asyncio.gather(*(at(start + n / rate) for n in range(round(rate * seconds))))
    counter.cancel()
    return results, sum(counted) / max(len(counted), 1)
# [/fire]


async def reply(http: httpx.AsyncClient) -> tuple[float | None, str]:
    """One streamed reply. Only "done" means complete."""
    first, end = None, "no done"
    try:
        async with http.stream("POST", "/v1/reply/stream", json={"text": "The parcel is late."}) as response:
            if response.status_code != 200:
                return None, str(response.status_code)
            async for text in response.aiter_lines():
                if text.startswith("data:"):
                    kind = json.loads(text[5:])["type"]
                    first = first or asyncio.get_running_loop().time()
                    end = kind if kind != "delta" else end
    except httpx.TransportError as e:
        end = type(e).__name__
    return first, end


async def main(args: argparse.Namespace) -> None:
    key = {"Authorization": f"Bearer {os.environ['RESOLVEDESK_KEY']}"}
    async with httpx.AsyncClient(base_url=URL, headers=key, timeout=60, limits=httpx.Limits(max_connections=None)) as http:
        for rate in args.rates:
            results, in_flight = await fire(rate, args.seconds, lambda: reply(http))
            good = [r for r in results if r.end == "done"]
            ends = ", ".join(f"{count} {end}" for end, count in Counter(r.end for r in results).most_common())
            print(f"\n{rate:g} for each second: {ends}. Error rate {1 - len(good) / len(results):.0%}")
            if good:
                print(line("first words", [r.first for r in good]))
                print(line("whole reply", [r.total for r in good]))
            mean = sum(r.total for r in results) / len(results)
            print(f"{'in flight':<14}{in_flight:.1f} counted, {Load(rate, mean, 0, 0).in_flight:.1f} by Little's law")
            await asyncio.sleep(2)  # the next round starts with an empty queue


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("rates", nargs="+", type=float)
    parser.add_argument("--seconds", type=float, default=10)
    asyncio.run(main(parser.parse_args()))
