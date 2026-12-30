"""One careful call to Claude: send, log, check, and only then use the answer.

New in I5: cached prompts. The log shows them, and cost() knows their prices."""
import argparse
import logging
import os
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, contextmanager
from typing import Literal

import anthropic
import httpx2
from anthropic import Anthropic, AsyncAnthropic
from anthropic.lib.streaming import AsyncMessageStream
from anthropic.types import Message, MessageParam, Usage
from dotenv import load_dotenv

from reliability import which_limit

# [setup]
log = logging.getLogger("claude")
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-6")
MAX_TOKENS = 4096  # thinking and answer share this
SYSTEM = "You are a support analyst. Answer in two sentences."

# The SDK takes the key and the address from the environment. load_dotenv() puts the key there from the file .env,
# in this folder or in one above it. A value that is already set in the terminal wins.
load_dotenv()
client = Anthropic(timeout=120, max_retries=2)
# [/setup]

# [cost]
# Dollars per million tokens (input, output), checked on 28 December 2026.
# The third number: a token read from the cache costs this share of the input price.
PRICES = {"claude-sonnet-5-6": (2.00, 10.00, 0.05),
          "claude-opus-5-6": (4.00, 20.00, 0.05),
          "claude-haiku-5-5": (0.10, 0.50, 0.10)}
LONG_HAIKU = (0.50, 2.50, 0.10)  # prompts over 100,000 tokens, cached ones included
WRITE_5M, WRITE_1H = 1.25, 2.00  # a token written to the cache, for 5 minutes or for 1 hour


def price(model: str, input_tokens: int, output_tokens: int, *,
          read: int = 0, written: int = 0, written_1h: int = 0) -> float | None:
    """Dollars, or None if we do not know the price. Never guess zero. Cached tokens are not part of input_tokens."""
    # TODO step 2: read costs the share in PRICES, written WRITE_5M and written_1h WRITE_1H times the input price.
    # For Haiku, all four kinds of input together decide whether the prompt is long.
    if model not in PRICES:
        return None
    per_input, per_output, share = PRICES[model]
    if model == "claude-haiku-5-5" and input_tokens > 100_000:
        per_input, per_output, share = LONG_HAIKU
    return (input_tokens * per_input + output_tokens * per_output) / 1_000_000


def cost(model: str, usage: Usage) -> float | None:
    # TODO step 2: give price() the cached tokens too. usage.cache_creation_input_tokens holds both kinds of writes,
    # and usage.cache_creation.ephemeral_1h_input_tokens says how many are for 1 hour. Every field can be None.
    if usage.cache_creation_input_tokens or usage.cache_read_input_tokens:
        return None
    return price(model, usage.input_tokens, usage.output_tokens)


def all_input(usage: Usage) -> int:
    """The size of the prompt. usage.input_tokens alone is only the part that has nothing to do with the cache."""
    # TODO step 2: add the tokens that were read from the cache and the ones that were written to it.
    return usage.input_tokens
# [/cost]


# [stops]
class ClaudeStopped(RuntimeError):
    """The API answered with 200, but this answer must not be used."""

    def __init__(self, reason: str, message: Message):
        super().__init__(f"{reason} (request_id={message._request_id})")
        self.reason, self.message = reason, message


class Truncated(ClaudeStopped):
    """The answer is cut off."""


class Refused(ClaudeStopped):
    """Claude declined to answer."""


def text_of(msg: Message) -> str:
    return "".join(block.text for block in msg.content if block.type == "text")


def finished(msg: Message) -> Message:
    """Return the message only if it is complete. Everything unknown is an error."""
    reason = msg.stop_reason
    if reason in ("max_tokens", "model_context_window_exceeded"):
        raise Truncated(reason, msg)
    if reason == "refusal":
        raise Refused(reason, msg)
    if reason == "tool_use" and any(block.type == "tool_use" for block in msg.content):
        return msg  # complete, but not an answer: Claude waits for the results
    if reason != "end_turn":
        raise ClaudeStopped(str(reason), msg)
    if not text_of(msg).strip():
        raise ClaudeStopped("empty answer", msg)
    return msg
# [/stops]


# [call]
CACHED = {"type": "ephemeral"}  # for 5 minutes, and every read starts the 5 minutes again


# [request]
def request(messages: list[MessageParam], *, system: str = SYSTEM, max_tokens: int = MAX_TOKENS,
            effort: str = "medium", output_format: dict | None = None,
            tools: list[dict] | None = None, tool_choice: dict | None = None,
            cache: Literal["system", "conversation"] | None = None) -> dict:
    """cache="system": the tools and the system prompt will come again, with other messages.
    cache="conversation": the messages will come again too, with more behind them."""
    config = {"effort": effort}
    if output_format:
        config["format"] = output_format
    body = {"model": MODEL, "max_tokens": max_tokens, "system": system,
            "messages": messages, "output_config": config}
    if tools:
        body["tools"] = tools
    if tool_choice:
        body["tool_choice"] = tool_choice
    # TODO step 2: refuse a value that is not in the list above.
    # "system" and "conversation": send system as a list with one text block that has cache_control.
    # "conversation": also put cache_control at the top level of the body.
    return body
# [/request]


@contextmanager
def log_failures():
    start = time.monotonic()
    try:
        yield lambda: time.monotonic() - start
    except (anthropic.APIError, httpx2.TransportError) as e:  # the docs name both for a broken stream
        limit = f" limit={which_limit(e)}" if isinstance(e, anthropic.RateLimitError) else ""
        log.error("claude failed error=%s status=%s%s request_id=%s seconds=%.1f", type(e).__name__,
                  getattr(e, "status_code", None), limit, getattr(e, "request_id", None), time.monotonic() - start)
        raise


def message(msg: Message) -> Message:
    if not isinstance(msg, Message):
        raise anthropic.APIConnectionError(message="the reply was not JSON from the API", request=None)
    return msg


def call_claude(messages: list[MessageParam], **options) -> Message:
    with log_failures() as seconds:
        msg = message(client.messages.create(**request(messages, **options)))
    record(msg, seconds())  # before the check: a cut-off answer costs money too
    return finished(msg)


async def call_claude_async(client: AsyncAnthropic, messages: list[MessageParam], **options) -> Message:
    with log_failures() as seconds:
        msg = message(await client.messages.create(**request(messages, **options)))
    record(msg, seconds())
    return finished(msg)


# [stream]
@asynccontextmanager
async def stream_claude(client: AsyncAnthropic, messages: list[MessageParam],
                        **options) -> AsyncIterator[AsyncMessageStream]:
    """Errors before the first event are raised here, on entry. The SDK repeats those requests, never a started stream."""
    with log_failures() as seconds:
        async with client.messages.stream(**request(messages, **options)) as stream:
            if "text/event-stream" not in stream.response.headers.get("content-type", ""):
                raise anthropic.APIConnectionError(message="the reply was not a stream from the API", request=None)
            try:
                yield stream
            finally:
                msg = stream._current_snapshot_or_none()
                if msg and msg.stop_reason:
                    msg._request_id = stream.request_id  # the SDK sets it only without streaming
                    record(msg, seconds())
                else:
                    log.warning("claude stream ended early request_id=%s in=%s out=unknown cost=unknown seconds=%.1f",
                                stream.request_id, msg.usage.input_tokens if msg else "unknown", seconds())


async def last_message(stream: AsyncMessageStream) -> Message:
    """The whole message, or an error. The text alone never tells you whether it is complete."""
    msg = await stream.get_final_message()
    if msg.stop_reason is None:  # closed politely, but too early: the SDK reports no error
        raise anthropic.APIConnectionError(message="the stream ended without a stop reason", request=None)
    msg._request_id = stream.request_id
    return finished(msg)
# [/stream]


# [record]
def record(msg: Message, seconds: float) -> None:
    usage, dollars = msg.usage, cost(MODEL, msg.usage)
    details = usage.output_tokens_details
    log.info("claude request_id=%s model=%s stop=%s in=%d cached=%d written=%d out=%d thinking=%d cost=%s seconds=%.1f",
             msg._request_id, msg.model, msg.stop_reason, all_input(usage), usage.cache_read_input_tokens or 0,
             usage.cache_creation_input_tokens or 0, usage.output_tokens, details.thinking_tokens if details else 0,
             "unknown" if dollars is None else f"${dollars:.6f}", seconds)
# [/record]


def ask(question: str, **options) -> str:
    return text_of(call_claude([{"role": "user", "content": question}], **options))
# [/call]


# [explain]
def explain(error: Exception) -> str:
    """A sentence for the customer. The details stay in the log."""
    match error:
        case Truncated():
            return "The answer was cut off, so we are not showing it."
        case Refused():
            return "The assistant cannot help with this request. A person will look at it."
        case anthropic.EnforcedSpendLimitReachedError():
            return "Something is wrong on our side. A person will look at it."
        case anthropic.RateLimitError() | anthropic.InternalServerError() | anthropic.APIConnectionError():
            return "The assistant is busy. Please try again in a minute."
        case _:
            return "Something is wrong on our side. A person will look at it."
# [/explain]


# [main]
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="?", default="Customer was charged twice. What should we check first?")
    parser.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--max-tokens", type=int, default=MAX_TOKENS)
    args = parser.parse_args()
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.INFO)
    log.info("sending to %s", client.base_url)
    try:
        print(ask(args.question, effort=args.effort, max_tokens=args.max_tokens))
    except (ClaudeStopped, anthropic.APIError) as e:
        sys.exit(explain(e))
# [/main]
