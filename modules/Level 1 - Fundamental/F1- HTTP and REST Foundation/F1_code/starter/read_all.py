"""Read every order, page by page, from an API that fails and stalls.

Run: python read_all.py            all orders
     python read_all.py open       only one status"""
import random
import sys
import time
from collections.abc import Iterator
from uuid import uuid4

import httpx

BASE_URL = "http://127.0.0.1:9001/v1"
RETRYABLE = {429, 500, 502, 503, 504}


def get_page(http: httpx.Client, params: dict, attempts: int = 8) -> dict:
    """GET changes nothing on the server, so repeating it is safe."""
    # TODO step 8: send X-Request-ID, retry RETRYABLE codes and httpx.TransportError,
    # wait between attempts (at least Retry-After), stop after `attempts`.
    r = http.get("/orders", params=params)
    r.raise_for_status()
    return r.json()


def read_all(http: httpx.Client, **filters: str) -> Iterator[dict]:
    params = {**filters, "limit": 50}
    while True:
        page = get_page(http, params)
        yield from page["data"]
        if page["next_cursor"] is None:
            return
        params["cursor"] = page["next_cursor"]


if __name__ == "__main__":
    chosen = {"status": sys.argv[1]} if len(sys.argv) > 1 else {}
    with httpx.Client(base_url=BASE_URL, timeout=2.0) as client:
        ids = [order["id"] for order in read_all(client, **chosen)]
    print(f"Read {len(ids)} orders, {len(set(ids))} unique")
