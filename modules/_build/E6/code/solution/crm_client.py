"""The client for the Orders API: names an action, repeats a request only if that is safe, and waits in between."""
import asyncio
import hashlib
import json
import logging
import random
import re

import httpx
from opentelemetry.trace import SpanKind

from tracing import failed, note, span, traceparent

log = logging.getLogger("resolvedesk.orders")


def idempotency_key(tenant: str, ticket: str, action: str, order_id: str) -> str:
    """The name of one business action. The same action always gives the same key, even on a rerun."""
    return hashlib.sha256(json.dumps([tenant, ticket, action, order_id]).encode()).hexdigest()


class CRMClient:
    name = "orders"  # for the log
    RETRYABLE = {429, 500, 502, 503, 504}
    MOST_WAIT = 30  # seconds. If the server asks for more, give up instead of asking too early

    def __init__(self, http: httpx.AsyncClient, max_attempts: int = 4, retries=None, breaker=None):
        self.http = http
        self.max_attempts = max_attempts
        self.retries = retries  # a RetryBudget, shared by all calls (challenge of I3)
        self.breaker = breaker  # a gateway.Breaker, shared by all clients of the same system

    # [request]
    async def _request(self, method: str, url: str, safe: bool = False, **kw) -> httpx.Response:
        """safe: only for a POST that changes nothing. The caller knows this, and the method does not show it."""
        safe = safe or method == "GET" or "Idempotency-Key" in kw.get("headers", {})
        if self.retries:
            self.retries.earn()
        problem = None
        for attempt in range(1, self.max_attempts + 1):
            if self.breaker and not self.breaker.allow():  # do not wait for a system that has just let five others wait
                raise problem or httpx.ConnectError(f"{self.name}: breaker open, nothing was sent")
            wait = random.uniform(0, min(8.0, 0.25 * 2**attempt))  # full jitter: 0.5, 1, 2, 4, 8 seconds at most
            try:
                r = await self._attempt(method, url, attempt, **kw)
                self._tell(r.status_code < 500)  # a 404 or a 429 is an answer, so the system works
                r.raise_for_status()
                return r
            except httpx.HTTPStatusError as e:
                if e.response.status_code not in self.RETRYABLE:
                    raise  # a clear no stays a no
                problem, name = e, e.response.status_code
                asked = e.response.headers.get("retry-after", "")
                if asked.isdecimal():
                    wait += int(asked)  # plus the random part, so that not everybody returns in the same moment
            except httpx.TransportError as e:  # no answer: perhaps nothing happened, perhaps everything
                self._tell(False)
                problem, name = e, type(e).__name__
            again = safe and attempt < self.max_attempts and wait <= self.MOST_WAIT
            again = again and (self.retries is None or self.retries.spend())
            log.warning("%s %s %s attempt=%d failed=%s %s", self.name, method, url, attempt, name,
                        f"again in {wait:.1f} s" if again else "giving up")
            if not again:
                raise problem
            await asyncio.sleep(wait)

    def _tell(self, ok: bool) -> None:
        if self.breaker:
            self.breaker.record(ok)
    # [/request]

    async def _attempt(self, method: str, url: str, attempt: int, headers: dict | None = None, **kw) -> httpx.Response:
        """One request with a span of its own. The Orders API gets the address of this span in a header."""
        name = f"{method} {re.sub('ord_[0-9]+', '{order_id}', url)}"  # one name for all orders
        with span(name, {"http.request.method": method, "http.request.resend_count": attempt - 1 or None}, SpanKind.CLIENT):
            if here := traceparent():
                headers = {**(headers or {}), "traceparent": here}
            r = await self.http.request(method, url, headers=headers, **kw)
            note({"http.response.status_code": r.status_code})
            if r.is_error:
                failed(str(r.status_code))
            return r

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
