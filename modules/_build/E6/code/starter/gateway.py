"""The one door to all models: which model answers, when to try another one, who may spend how much.

It has messages.create() and messages.stream() like the client of the SDK, so the rest of the code does not change."""
import asyncio
import copy
import json
import os
import re
import sqlite3
import time
from collections import deque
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

# Callers may name these too, but nobody falls back to them. Each prompt version was tested with its own model
ALSO = ("claude-sonnet-5-6", "claude-haiku-5-5")
ROUTE = tuple(dict.fromkeys((MODEL, "claude-opus-5-6", OLLAMA)))  # in this order, each one only once
MODEL_SECONDS = 40  # for one model, with its repeat. Two of them fit into the 90 seconds of app.py
COOLDOWN = float(os.getenv("BREAKER_SECONDS", 30))  # how long a breaker stays open before it tests the model again


def provider_of(model: str) -> str:
    return "ollama" if model.startswith("ollama/") else "claude"


# [temporary]
SPENT = (anthropic.EnforcedSpendLimitReachedError, anthropic.ContractSpendLimitReachedError)
EXPECTED = (anthropic.APIError, httpx2.TransportError, TimeoutError, spend.OverBudget, ProviderDown, CannotDo)


def temporary(e: Exception) -> bool:
    """May another model do better? Not if the request is wrong, the key is wrong or the money is gone."""
    if isinstance(e, SPENT):
        return False  # a 429 that is true for every Claude model, until next month
    if isinstance(e, anthropic.APIStatusError):
        return e.status_code == 429 or e.status_code >= 500
    return isinstance(e, (anthropic.APIConnectionError, httpx2.TransportError, TimeoutError, ProviderDown))


def healthy(e: Exception) -> bool:
    """Does the model itself work? A 429 or 400 is an answer, and says nothing bad about the model."""
    return not temporary(e) or isinstance(e, anthropic.RateLimitError)


def why(e: Exception) -> str:
    """For the log and the trace. Our own exceptions have safe texts. Others may quote the customer."""
    if isinstance(e, (ProviderDown, CannotDo)):
        return str(e)
    return str(getattr(e, "status_code", None) or type(e).__name__)
# [/temporary]


# [breaker]
class Breaker:
    """Closed: everything passes. Open: nothing passes. After the cooldown, one request at a time may test the model."""

    def __init__(self, threshold: int = 5, cooldown: float = COOLDOWN, clock: Callable[[], float] = time.monotonic):
        self.threshold, self.cooldown, self.clock = threshold, cooldown, clock
        self.failures = 0  # one after another
        self.open_until: float | None = None  # None: the breaker is closed

    def allow(self) -> bool:
        if self.open_until is None:
            return True
        if self.clock() < self.open_until:
            return False
        self.open_until = self.clock() + self.cooldown  # this request is the test. The others wait for its result
        return True

    def record(self, ok: bool) -> None:
        if ok:
            self.failures, self.open_until = 0, None
            return
        self.failures += 1
        if self.failures >= self.threshold:
            self.open_until = self.clock() + self.cooldown
# [/breaker]


# [rate]
class RateBreaker(Breaker):
    """Also opens for a model that fails often, but never many times one after another."""

    def __init__(self, window: int = 20, share: float = 0.5, **options):
        super().__init__(**options)
        self.results, self.share = deque(maxlen=window), share

    def record(self, ok: bool) -> None:
        if self.open_until is not None:  # the result of a test decides alone
            self.results.clear()
        super().record(ok)
        self.results.append(ok)
        if len(self.results) == self.results.maxlen and self.results.count(False) >= self.share * len(self.results):
            self.open_until = self.clock() + self.cooldown
# [/rate]


class Unavailable(ConnectionError):
    """No model was even asked: every breaker is open, or the tenant has not approved what is left."""


FAILURES = (*EXPECTED, Unavailable)  # everything that a caller of the gateway has to expect


# [guess]
def most(model: str, body: dict) -> float:
    """The most that this request can cost. The guess for the prompt is rough, the limit for the answer is exact."""
    text = json.dumps([body.get("tools"), body["system"], body["messages"]], ensure_ascii=False,
                      default=lambda block: block.model_dump())
    text, files = re.subn(r'"data": "[^"]{100,}"', "", text)  # pictures are not paid by the letter
    tokens = len(text.encode()) // 3 + files * 15_000
    return price(model, 0, body["max_tokens"], written=tokens, geo=body.get("inference_geo"))  # as if all was written to the cache


def never_arrived(e: Exception) -> bool:
    return isinstance(e.__cause__, httpx2.ConnectError)
# [/guess]


def in_tool_loop(body: dict) -> bool:
    content = body["messages"][-1]["content"]
    return isinstance(content, list) and any(
        isinstance(block, dict) and block["type"] == "tool_result" for block in content)


class Gateway:
    def __init__(self, client: AsyncAnthropic, local: httpx.AsyncClient, db: sqlite3.Connection, tenant: Tenant,
                 route: tuple[str, ...] = ROUTE, also: tuple[str, ...] = ALSO, clock: Callable[[], float] = time.monotonic,
                 breaker: Callable[..., Breaker] = Breaker):
        if unknown := [model for model in (*route, *also) if price(model, 0, 0) is None]:
            raise ValueError(f"no price for {unknown}")  # we cannot limit what we cannot count
        self.client, self.local, self.db, self.tenant, self.route = client, local, db, tenant, route
        self.breakers = {model: breaker(clock=clock) for model in (*route, *also)}
        self.messages = self  # so that gateway.messages.create() works
        self.base_url = client.base_url

    # [shop]
    def for_tenant(self, tenant: Tenant) -> "Gateway":
        """The same doors for another shop. They share the client and the breakers: if a model is down, it is down for all."""
        mine = copy.copy(self)
        mine.tenant = tenant
        mine.messages = mine
        return mine
    # [/shop]

    # [first]
    async def first(self, body: dict, send: Callable[[dict], Awaitable]) -> tuple[object, int]:
        """Ask one model after the other. Gives the first answer, and the row with its reservation."""
        if body["model"] not in self.breakers:
            raise ValueError(f"{body['model']} is not in the route")
        models = [body["model"]]
        if not in_tool_loop(body):  # in the middle of a loop, the model stays
            models += [model for model in self.route if model != body["model"]]
        trouble, error = [], None
        for model in models:
            if reason := self.tenant.refuses(model):
                trouble.append(f"{model}: {reason}")
                continue
            if not self.breakers[model].allow():
                trouble.append(f"{model}: breaker open")
                continue
            try:
                answer, row = await self.one({**body, "model": model}, send)
            except EXPECTED as e:
                if isinstance(e, spend.OverBudget):
                    log.error("gateway limit %s", e)
                if not trouble and not temporary(e):
                    raise  # our own mistake. Another model would say the same
                trouble.append(f"{model}: {why(e)}")
                if temporary(e):
                    error = error or e  # a broken fallback must not hide that the first failure will pass
                continue
            if trouble:  # never fall back in silence
                log.warning("gateway fallback to=%s because=%s", model, trouble)
                note({"resolvedesk.fallback": "; ".join(trouble)})
            return answer, row
        log.error("gateway found no model tenant=%s because=%s", self.tenant.name, trouble)
        note({"resolvedesk.fallback": "; ".join(trouble)})
        raise error or Unavailable("; ".join(trouble))
    # [/first]

    # [one]
    async def one(self, body: dict, send: Callable[[dict], Awaitable]) -> tuple[object, int]:
        """Reserve the money, ask one model, and tell the breaker."""
        model = body["model"]
        if self.tenant.geo != "global" and provider_of(model) == "claude":
            body = {**body, "inference_geo": self.tenant.geo}
        row = spend.reserve(self.db, self.tenant.name, model, most(model, body), self.tenant.dollars_a_day)
        try:
            async with asyncio.timeout(MODEL_SECONDS):
                answer = await send(body)
        except EXPECTED as e:
            if not isinstance(e, CannotDo):  # then nobody asked the model
                self.tell(model, healthy(e))
            if isinstance(e, (anthropic.APIStatusError, ProviderDown, CannotDo)) or never_arrived(e):
                spend.settle(self.db, row, 0)  # refused, so not paid. After a timeout, we cannot know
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
        if (dollars := cost(msg.model, msg.usage)) is not None:  # an unknown price keeps the reservation
            spend.settle(self.db, row, dollars)
        if self.tenant.geo not in ("global", msg.usage.inference_geo) and provider_of(msg.model) == "claude":
            log.error("gateway wrong place shop=%s wanted=%s was=%s", self.tenant.name, self.tenant.geo, msg.usage.inference_geo)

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
        with spend.connect() as db:  # current() is for programs of one shop. app.py and worker.py use for_tenant()
            yield Gateway(client, local, db, tenants.current())
# [/connect]
