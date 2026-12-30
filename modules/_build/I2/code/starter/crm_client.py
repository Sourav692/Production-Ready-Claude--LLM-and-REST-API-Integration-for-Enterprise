"""The client for the Orders API: names an action, repeats a request only if that is safe, and waits in between."""
import asyncio
import hashlib
import json
import logging
import random
from uuid import uuid4  # TODO step 3: remove it, when idempotency_key is right

import httpx

log = logging.getLogger("resolvedesk.orders")


# [key]
def idempotency_key(tenant: str, ticket: str, action: str, order_id: str) -> str:
    """The name of one business action. The same action always gives the same key, even on a rerun."""
    # TODO step 3: a random name is new on every run. Build it from the four parts.
    # json.dumps([...]) keeps the parts apart, hashlib.sha256(...).hexdigest() gives a fixed length.
    return uuid4().hex
# [/key]


# [request]
class CRMClient:
    RETRYABLE = {429, 500, 502, 503, 504}
    MOST_WAIT = 30  # seconds. If the server asks for more, give up instead of asking too early

    def __init__(self, http: httpx.AsyncClient, max_attempts: int = 4):
        self.http = http
        self.max_attempts = max_attempts

    async def _request(self, method: str, url: str, **kw) -> httpx.Response:
        safe = method == "GET" or "Idempotency-Key" in kw.get("headers", {})
        # TODO step 3: try up to self.max_attempts times, but only if the request is safe to repeat.
        # Repeat after httpx.TransportError and after a status in RETRYABLE. Raise everything else at once.
        # Wait random.uniform(0, x) seconds with x = 0.5, 1, 2, 4, then 8. Add the number in Retry-After, if there
        # is one. If the wait is longer than MOST_WAIT, give up. Log every failed attempt. At the end, raise the error.
        r = await self.http.request(method, url, **kw)
        r.raise_for_status()
        return r
# [/request]

# [calls]
    async def get_order(self, order_id: str) -> dict:
        return (await self._request("GET", f"/orders/{order_id}")).json()

    async def list_orders(self, customer_id: str):
        cursor = None
        while True:
            params = {"customer_id": customer_id, "limit": 100}
            if cursor:
                params["cursor"] = cursor
            page = (await self._request("GET", "/orders", params=params)).json()
            for item in page["data"]:
                yield item
            cursor = page.get("next_cursor")
            if not cursor:
                return

    async def refund(self, order_id: str, amount: int, key: str) -> dict:
        """400, 403, 404, 409 and 422 are a clear no. After any other error, the refund may have been paid."""
        r = await self._request("POST", f"/orders/{order_id}/refunds",
                                json={"amount": amount}, headers={"Idempotency-Key": key})
        return r.json()
# [/calls]
