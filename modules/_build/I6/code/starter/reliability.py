"""Three limits that protect ResolveDesk and the systems behind it.

Gate: how many requests are worked on, and how many may wait.
Allowance: how many calls one request may cause, whatever Claude decides.
which_limit: which limit of the Claude API a 429 is about."""
import asyncio
from contextvars import ContextVar

import anthropic
from opentelemetry.trace import SpanKind

from tracing import failed, note, span


# [gate]
class Full(Exception):
    """All places are taken, and so are the places to wait. Come back later."""


class Gate:
    """At most `running` at work and `waiting` in the queue. Everybody else hears no at once."""

    def __init__(self, running: int, waiting: int):
        self.slots = asyncio.Semaphore(running)
        self.places = running + waiting
        self.inside = 0  # at work or waiting

    async def __aenter__(self) -> None:
        if self.inside >= self.places:
            raise Full
        self.inside += 1
        try:
            await self.slots.acquire()  # first come, first served
        except BaseException:  # gave up while waiting, for example because of the deadline
            self.inside -= 1
            raise

    async def __aexit__(self, *_) -> None:
        self.inside -= 1
        self.slots.release()
# [/gate]


# [allowance]
class OverAllowance(Exception):
    """This request has caused enough calls. Something is wrong with it, or with the systems behind us."""


class Allowance:
    def __init__(self, calls: int):
        self.calls = calls
        self.used = 0

    def take(self) -> None:
        if self.used >= self.calls:
            raise OverAllowance(f"{self.calls} calls are used up")
        self.used += 1


# Each request to our app has its own value. Tasks that it starts see the same object.
allowance: ContextVar[Allowance | None] = ContextVar("allowance", default=None)


def take_one() -> None:
    if mine := allowance.get():
        mine.take()


async def count_http(request) -> None:
    """Event hook for httpx. It runs for every request that goes out."""
    take_one()
# [/allowance]


# [middleware]
MOST_WAIT = 10  # seconds. A longer pause would only block a place at the gate


async def guard_claude(request, call_next):
    """Middleware for AsyncAnthropic. The SDK runs it for every attempt, and does not retry what take_one raises."""
    take_one()
    # the SDK has one span for the whole call. With this one for each attempt, you see the repeats and the pauses
    with span("POST /v1/messages", {"http.request.method": "POST"}, SpanKind.CLIENT):
        response = await call_next(request)
        note({"http.response.status_code": response.status_code,
              "anthropic.request.id": response.headers.get("request-id")})
        if response.status_code >= 400:
            failed(str(response.status_code))
    try:
        wait = float(response.headers.get("retry-after", 0))
    except ValueError:  # the header may also hold a date
        wait = 0
    if wait > MOST_WAIT:
        response.headers["x-should-retry"] = "false"  # the SDK obeys this header, and raises the error now
    return response
# [/middleware]


# [which]
def which_limit(e: anthropic.RateLimitError) -> str:
    """The name for the log. Every kind of 429 needs another answer."""
    match e:
        case anthropic.EnforcedSpendLimitReachedError() | anthropic.ContractSpendLimitReachedError():
            return "spend"
        case anthropic.RampLimitExceededError():
            return "ramp"
        case anthropic.types.SchemaCompilationRateLimitExceededError():
            return "schemas"
    empty = [name for name in ("requests", "input-tokens", "output-tokens")
             if e.response.headers.get(f"anthropic-ratelimit-{name}-remaining") == "0"]
    return ",".join(empty) or "unknown"
# [/which]
