"""Put the login under load.

python load_test.py burst        50 requests at the same moment
python load_test.py soak 300     steady traffic for 300 seconds"""
import asyncio
import logging
import sys
import time
from collections import Counter

import httpx

from crm_client import CRMClient
from token_client import TokenError, orders_http


async def call(crm: CRMClient, results: Counter) -> None:
    try:
        await crm.get_order("ord_0001")
        results["ok"] += 1
    except httpx.HTTPStatusError as e:
        results[str(e.response.status_code)] += 1
    except (httpx.TransportError, TokenError) as e:
        results[type(e).__name__] += 1


async def main(mode: str, seconds: float) -> None:
    results, start = Counter(), time.monotonic()
    async with orders_http() as http:
        crm = CRMClient(http)

        async def worker() -> None:
            while time.monotonic() - start < seconds:
                await call(crm, results)
                await asyncio.sleep(0.2)

        jobs = ([call(crm, results) for _ in range(50)] if mode == "burst"
                else [worker() for _ in range(5)])
        await asyncio.gather(*jobs)
        print(f"Finished in {time.monotonic() - start:.1f} s")
        print(f"What the caller saw:      {dict(results)}")
        print(f"401 hidden by the client: {http.auth.refused}")
        print(f"Token endpoint answers:   {dict(http.auth.tokens.calls)}")


if __name__ == "__main__":
    if sys.argv[1:2] not in (["burst"], ["soak"]):
        sys.exit(__doc__)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 300))
