"""The one door to all models: which model answers, when to try another one, who may spend how much.

It has messages.create() and messages.stream() like the client of the SDK, so the rest of the code does not change."""
import asyncio
import json
import os
import re
import sqlite3
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager

import anthropic
import httpx
import httpx2
from anthropic import AsyncAnthropic
from anthropic.lib.streaming import AsyncMessageStream
from anthropic.types import Message

import spend
import tenants
from first_call import MODEL, cost, log, message, price
from local_model import OLLAMA, CannotDo, ProviderDown, ask_local
from reliability import guard_claude
from tenants import Tenant
from tracing import note

ROUTE = tuple(dict.fromkeys((MODEL, "claude-opus-5-6", OLLAMA)))  # in this order, each one only once
MODEL_SECONDS = 40  # for one model, with its repeat. Two of them fit into the 90 seconds of app.py


def provider_of(model: str) -> str:
    return "ollama" if model.startswith("ollama/") else "claude"


# [temporary]
SPENT = (anthropic.EnforcedSpendLimitReachedError, anthropic.ContractSpendLimitReachedError)
EXPECTED = (anthropic.APIError, httpx2.TransportError, TimeoutError, spend.OverBudget, ProviderDown, CannotDo)


def temporary(e: Exception) -> bool:
    """May another model do better? Not if the request is wrong, the key is wrong or the money is gone."""
    # TODO step 2: False for SPENT. For another APIStatusError, look at e.status_code: 429 and everything from 500 on is
    # temporary. No answer at all is temporary too: APIConnectionError, httpx2.TransportError, TimeoutError, ProviderDown.
    return False


def healthy(e: Exception) -> bool:
    """Does the model itself work? A 429 or 400 is an answer, and says nothing bad about the model."""
    # TODO step 2: a failure that is not temporary says nothing bad about the model. A RateLimitError neither.
    return True


def why(e: Exception) -> str:
    """For the log and the trace. Our own exceptions have safe texts. Others may quote the customer."""
    if isinstance(e, (ProviderDown, CannotDo)):
        return str(e)
    return str(getattr(e, "status_code", None) or type(e).__name__)
# [/temporary]


# [breaker]
class Breaker:
    """Closed: everything passes. Open: nothing passes. After the cooldown, one request at a time may test the model."""

    def __init__(self, threshold: int = 5, cooldown: float = 30, clock: Callable[[], float] = time.monotonic):
        self.threshold, self.cooldown, self.clock = threshold, cooldown, clock
        self.failures = 0  # one after another
        self.open_until: float | None = None  # None: the breaker is closed

    def allow(self) -> bool:
        # TODO step 2: closed: True. Open and too early: False. After that, this one request is the test: move open_until
        # one cooldown into the future, so that all others keep waiting, and return True.
        return True

    def record(self, ok: bool) -> None:
        # TODO step 2: a success closes the breaker and forgets the failures. A failure counts, and from the threshold on,
        # it opens the breaker for one cooldown.
        pass
# [/breaker]


class Unavailable(ConnectionError):
    """No model was even asked: every breaker is open, or the tenant has not approved what is left."""


FAILURES = (*EXPECTED, Unavailable)  # everything that a caller of the gateway has to expect


# [guess]
def most(model: str, body: dict) -> float:
    """The most that this request can cost. The guess for the prompt is rough, the limit for the answer is exact."""
    # TODO step 4: write tools, system and messages as JSON (blocks from the SDK need default=lambda b: b.model_dump()).
    # Take out long base64 data and count it as 15,000 tokens for each file. Guess one token for three bytes of the rest.
    # Ask price() as if the whole prompt was written to the cache and the answer was as long as max_tokens.
    return 0.0


def never_arrived(e: Exception) -> bool:
    return isinstance(e.__cause__, httpx2.ConnectError)
# [/guess]


def in_tool_loop(body: dict) -> bool:
    content = body["messages"][-1]["content"]
    return isinstance(content, list) and any(
        isinstance(block, dict) and block["type"] == "tool_result" for block in content)


class Gateway:
    def __init__(self, client: AsyncAnthropic, local: httpx.AsyncClient, db: sqlite3.Connection, tenant: Tenant,
                 route: tuple[str, ...] = ROUTE, clock: Callable[[], float] = time.monotonic,
                 breaker: Callable[..., Breaker] = Breaker):
        if unknown := [model for model in route if price(model, 0, 0) is None]:
            raise ValueError(f"no price for {unknown}")  # we cannot limit what we cannot count
        self.client, self.local, self.db, self.tenant, self.route = client, local, db, tenant, route
        self.breakers = {model: breaker(clock=clock) for model in route}
        self.messages = self  # so that gateway.messages.create() works
        self.base_url = client.base_url

    # [first]
    async def first(self, body: dict, send: Callable[[dict], Awaitable]) -> tuple[object, int]:
        """Ask one model after the other. Gives the first answer, and the row with its reservation."""
        if body["model"] not in self.breakers:
            raise ValueError(f"{body['model']} is not in the route")
        # TODO step 3: one model after the other, the one in body["model"] first. In a tool loop, only that one.
        # - Not approved by self.tenant, or breaker open: go on with the next. Keep the reason in a list.
        # - Not temporary, and it is the first trouble: raise. Our mistake is the same for everybody.
        # - An OverBudget: log.error("gateway limit %s", e), so that somebody hears of it.
        # - Every other expected failure: go on. Remember the first temporary one.
        # - An answer after some trouble: log.warning and note({"resolvedesk.fallback": ...}).
        # - Nobody is left: raise the first temporary failure, or Unavailable.
        return await self.one(body, send)
    # [/first]

    # [one]
    async def one(self, body: dict, send: Callable[[dict], Awaitable]) -> tuple[object, int]:
        """Reserve the money, ask one model, and tell the breaker."""
        model = body["model"]
        row = 0  # TODO step 4: reserve most(model, body) dollars for this tenant. This may raise OverBudget
        try:
            async with asyncio.timeout(MODEL_SECONDS):
                answer = await send(body)
        except EXPECTED as e:
            if not isinstance(e, CannotDo):  # then nobody asked the model
                self.tell(model, healthy(e))
            if isinstance(e, (anthropic.APIStatusError, ProviderDown, CannotDo)) or never_arrived(e):
                pass  # TODO step 4: settle this row with 0 dollars. After a timeout, we cannot know
            raise
        self.tell(model, True)
        return answer, row
    # [/one]

    def tell(self, model: str, ok: bool) -> None:
        breaker = self.breakers[model]
        before = breaker.open_until is None
        breaker.record(ok)
        if before != (breaker.open_until is None):
            log.warning("gateway breaker model=%s %s", model, "closed, requests pass again" if ok else "open")

    def settle(self, row: int, msg: Message) -> None:
        pass  # TODO step 4: settle the row with the cost of msg.model. An unknown price keeps the reservation

    # [public]
    async def create(self, **body) -> Message:
        async def send(body: dict) -> Message:
            if provider_of(body["model"]) == "ollama":
                return await ask_local(self.local, body)
            return message(await self.client.messages.create(**body))  # a web page instead of JSON is a failure

        msg, row = await self.first(body, send)
        self.settle(row, msg)
        return msg

    @asynccontextmanager
    async def stream(self, **body) -> AsyncIterator[AsyncMessageStream]:
        """Falls back only until the stream begins. After that, somebody has already read the first words."""
        async with AsyncExitStack() as stack:
            async def send(body: dict) -> AsyncMessageStream:
                if provider_of(body["model"]) == "ollama":
                    raise CannotDo("no streams")
                return await stack.enter_async_context(self.client.messages.stream(**body))

            stream, row = await self.first(body, send)
            try:
                yield stream
            finally:
                msg = stream._current_snapshot_or_none()
                if msg and msg.stop_reason:
                    self.settle(row, msg)
    # [/public]


# [connect]
@asynccontextmanager
async def connect() -> AsyncIterator[Gateway]:
    """For every program that talks to a model. max_retries=1: one repeat for a hiccup, then the next model."""
    async with (AsyncAnthropic(timeout=MODEL_SECONDS, max_retries=1, middleware=[guard_claude]) as client,
                httpx.AsyncClient(base_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"), timeout=MODEL_SECONDS) as local):
        with spend.connect() as db:
            yield Gateway(client, local, db, tenants.current())
# [/connect]
