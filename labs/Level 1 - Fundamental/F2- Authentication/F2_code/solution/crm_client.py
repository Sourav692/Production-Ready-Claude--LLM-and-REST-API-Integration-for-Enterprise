import asyncio
import hashlib
import random

import httpx


def idempotency_key(tenant: str, ticket: str, action: str, amount: int) -> str:
    """The same business action always gives the same key, even on a rerun."""
    raw = f"{tenant}:{ticket}:{action}:{amount}"
    return hashlib.sha256(raw.encode()).hexdigest()


class CRMClient:
    RETRYABLE = {429, 500, 502, 503, 504}

    def __init__(self, http: httpx.AsyncClient, max_attempts: int = 4):
        self.http = http
        self.max_attempts = max_attempts

    async def _request(self, method: str, url: str, **kw) -> httpx.Response:
        safe = method == "GET" or "Idempotency-Key" in kw.get("headers", {})
        for attempt in range(self.max_attempts):
            last = attempt == self.max_attempts - 1
            wait = random.uniform(0, min(8.0, 0.5 * 2**attempt))  # full jitter
            try:
                r = await self.http.request(method, url, **kw)
            except httpx.TransportError:
                if last or not safe:
                    raise
            else:
                if r.status_code not in self.RETRYABLE or last or not safe:
                    r.raise_for_status()
                    return r
                header = r.headers.get("retry-after", "")
                if header.isdigit():
                    wait = float(header)
            await asyncio.sleep(wait)
        raise RuntimeError("unreachable")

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
        r = await self._request(
            "POST", f"/orders/{order_id}/refunds",
            json={"amount": amount}, headers={"Idempotency-Key": key},
        )
        return r.json()
