"""Three limits that protect ResolveDesk and the systems behind it.

Gate: how many requests are worked on, and how many may wait.
Allowance: how many calls one request may cause, whatever Claude decides.
which_limit: which limit of the Claude API a 429 is about."""
import asyncio
from contextvars import ContextVar

import anthropic


# [gate]
class Full(Exception):
    """All places are taken, and so are the places to wait. Come back later."""


class Gate:
    """At most `running` at work and `waiting` in the queue. Everybody else hears no at once."""

    def __init__(self, running: int, waiting: int):
        # TODO step 2: keep an asyncio.Semaphore for the places at work, and the number of all places.
        self.inside = 0  # at work or waiting

    async def __aenter__(self) -> None:
        # Raise Full if all places are taken. Otherwise count this request, and wait for the semaphore.
        # If waiting ends with an exception, also CancelledError, this request must not be counted any more.
        pass

    async def __aexit__(self, *_) -> None:
        # Give the place back.
        pass
# [/gate]


# [allowance]
class OverAllowance(Exception):
    """This request has caused enough calls. Something is wrong with it, or with the systems behind us."""


class Allowance:
    def __init__(self, calls: int):
        self.calls = calls
        self.used = 0

    def take(self) -> None:
        # TODO step 4: raise OverAllowance instead of allowing one call too many.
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
    # TODO step 4: take_one() before the call. After it, read the header retry-after. If it is a number above
    # MOST_WAIT, set the header x-should-retry of the response to "false". It may also hold a date.
    return await call_next(request)
# [/middleware]


# [which]
def which_limit(e: anthropic.RateLimitError) -> str:
    """The name for the log. Every kind of 429 needs another answer."""
    # TODO step 5: "spend" for the two spend limit errors of the SDK, "ramp", "schemas" (that class is in
    # anthropic.types). Otherwise the names of the limits whose header
    # anthropic-ratelimit-<requests, input-tokens or output-tokens>-remaining is "0". Otherwise "unknown".
    return "unknown"
# [/which]
