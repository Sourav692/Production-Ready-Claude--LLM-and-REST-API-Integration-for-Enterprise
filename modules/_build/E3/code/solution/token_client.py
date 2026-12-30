"""Get a token, share it, and replace it before it expires."""
# [cache]
import asyncio
import logging
import random
import time
from collections import Counter
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager

import httpx

from tenants import FIRST, setting

log = logging.getLogger("resolvedesk.auth")
RETRYABLE = {429, 500, 502, 503, 504}


class TokenError(RuntimeError):
    """No usable token. The message never holds a token or a secret."""


class TokenCache:
    """One token for the whole process, fetched by one task at a time."""

    def __init__(self, http: httpx.AsyncClient, client_id: str, client_secret: str,
                 scope: str = "", early: float = 10,
                 clock: Callable[[], float] = time.monotonic,
                 path: str = "/oauth/token", lifetime: float | None = None):
        """lifetime: seconds, for a system that does not say how long its token is valid, such as Salesforce."""
        self._http, self._path, self._lifetime = http, path, lifetime
        self._login = (client_id, client_secret)
        self._scope = scope
        self._early = early
        self._clock = clock
        self._lock = asyncio.Lock()
        self._token = ""
        self._refresh_at = 0.0
        self._blocked_until = 0.0
        self.calls = Counter()  # answers from the token endpoint, by status code

    def _good(self, rejected: str | None) -> bool:
        return (self._token not in ("", rejected)
                and self._clock() < self._refresh_at)

    async def get(self, rejected: str | None = None) -> str:
        """`rejected` is a token the API has just refused, whatever the clock says."""
        if self._good(rejected):
            return self._token
        async with self._lock:
            if not self._good(rejected):  # another task may have fetched it meanwhile
                await self._fetch()
            return self._token
# [/cache]

# [fetch]
    async def _fetch(self) -> None:
        """Asking twice only makes a second token, so a retry is safe."""
        if self._clock() < self._blocked_until:
            raise TokenError("Login failed a moment ago, not trying again yet")
        problem = ""
        for attempt in range(1, 4):
            asked_at = self._clock()  # before the call: the token ages in transit
            wait = random.uniform(0, 0.5 * 2**attempt)
            try:
                r = await self._http.post(self._path, auth=self._login, data={
                    "grant_type": "client_credentials", **({"scope": self._scope} if self._scope else {})})
            except httpx.TransportError as e:
                problem = type(e).__name__
            else:
                self.calls[r.status_code] += 1
                if r.status_code == 200:
                    try:
                        token, seconds = r.json()["access_token"], float(r.json().get("expires_in", self._lifetime))
                    except (ValueError, KeyError, TypeError):
                        problem = "unreadable answer"
                        break
                    # a very short token is used for half its life
                    self._refresh_at = asked_at + max(seconds - self._early, seconds / 2)
                    self._token = token
                    log.info("new token, valid for %.0f s", seconds)
                    return
                problem = f"status {r.status_code}"
                if r.status_code not in RETRYABLE:  # a wrong secret stays wrong
                    break
                header = r.headers.get("retry-after", "")
                if header.isdigit():
                    wait = max(wait, min(int(header), 30))
            if attempt < 3:
                await asyncio.sleep(wait)
        self._blocked_until = self._clock() + 5  # waiting tasks fail now, not in turn
        log.error("could not get a token: %s", problem)
        raise TokenError(f"Could not get a token: {problem}")
# [/fetch]


# [bearer]
class BearerAuth(httpx.Auth):
    """Plug into httpx.AsyncClient(auth=...). The code that sends requests stays the same."""

    def __init__(self, tokens: TokenCache, origin: str):
        self.tokens = tokens
        self.origin = httpx.URL(origin)
        self.refused = 0  # 401 answers from the API

    async def async_auth_flow(
            self, request: httpx.Request) -> AsyncGenerator[httpx.Request, httpx.Response]:
        ours, url = self.origin, request.url
        if (url.scheme, url.host, url.port) != (ours.scheme, ours.host, ours.port):
            raise TokenError(f"Refusing to send the token to {url.host}")
        token = await self.tokens.get()
        request.headers["Authorization"] = f"Bearer {token}"
        response = yield request
        if response.status_code == 401:  # refused before any work, so safe to repeat once
            self.refused += 1
            token = await self.tokens.get(rejected=token)
            request.headers["Authorization"] = f"Bearer {token}"
            yield request


@asynccontextmanager
async def orders_http(base: str = "http://127.0.0.1:9001", tenant: str = FIRST) -> AsyncIterator[httpx.AsyncClient]:
    """An HTTP client that is already logged in for one shop, with a token of its own. Pass it to CRMClient."""
    async with httpx.AsyncClient(base_url=base, timeout=5) as login:
        tokens = TokenCache(login, setting(tenant, "ORDERS_CLIENT_ID"), setting(tenant, "ORDERS_CLIENT_SECRET"))
        async with httpx.AsyncClient(base_url=f"{base}/v1", timeout=5,
                                     auth=BearerAuth(tokens, base)) as http:
            yield http
# [/bearer]
