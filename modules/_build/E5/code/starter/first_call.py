"""One careful call to Claude: send, log, check, and only then use the answer.

New in E5: an answer from a batch costs half.
New in E1: the model is a choice for each call, and the cost belongs to the model that has answered.
New in E4: the log and the span name the version of the prompt, if it has one."""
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
from tracing import note, prompt_version, span

log = logging.getLogger("claude")
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-6")
MAX_TOKENS = 4096  # thinking and answer share this
SYSTEM = "You are a support analyst. Answer in two sentences."

# The SDK takes the key and the address from the environment. load_dotenv() puts the key there from the file .env,
# in this folder or in one above it. A value that is already set in the terminal wins.
load_dotenv()
client = Anthropic(timeout=120, max_retries=2)

# Dollars per million tokens (input, output), checked on 28 December 2026.
# The third number: a token read from the cache costs this share of the input price.
PRICES = {"claude-sonnet-5-6": (2.00, 10.00, 0.05),
          "claude-opus-5-6": (4.00, 20.00, 0.05),
          "claude-haiku-5-5": (0.10, 0.50, 0.10)}
LONG_HAIKU = (0.50, 2.50, 0.10)  # prompts over 100,000 tokens, cached ones included
BATCH = 0.5  # everything in a batch costs half
US_ONLY = 1.1  # everything costs this much more with inference_geo="us"
WRITE_5M, WRITE_1H = 1.25, 2.00  # a token written to the cache, for 5 minutes or for 1 hour


def price(model: str, input_tokens: int, output_tokens: int, *,
          read: int = 0, written: int = 0, written_1h: int = 0, geo: str | None = None) -> float | None:
    """Dollars, or None if we do not know the price. Never guess zero. Cached tokens are not part of input_tokens."""
    if model.startswith("ollama/"):
        return 0.0  # runs on our own machine, so nobody sends a bill for tokens
    if model not in PRICES:
        return None
    per_input, per_output, share = PRICES[model]
    if model == "claude-haiku-5-5" and input_tokens + read + written + written_1h > 100_000:
        per_input, per_output, share = LONG_HAIKU
    full_price_tokens = input_tokens + read * share + written * WRITE_5M + written_1h * WRITE_1H
    return (full_price_tokens * per_input + output_tokens * per_output) / 1_000_000 * (US_ONLY if geo == "us" else 1)


# [cost]
def cost(model: str, usage: Usage) -> float | None:
    one_hour = usage.cache_creation.ephemeral_1h_input_tokens if usage.cache_creation else 0
    dollars = price(model, usage.input_tokens, usage.output_tokens, read=usage.cache_read_input_tokens or 0,
                    written=(usage.cache_creation_input_tokens or 0) - one_hour, written_1h=one_hour, geo=usage.inference_geo)
    return dollars  # TODO step 2: times BATCH, if usage.service_tier is "batch". No price (None) stays None
# [/cost]


def all_input(usage: Usage) -> int:
    """The size of the prompt. usage.input_tokens alone is only the part that has nothing to do with the cache."""
    return usage.input_tokens + (usage.cache_read_input_tokens or 0) + (usage.cache_creation_input_tokens or 0)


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


CACHED = {"type": "ephemeral"}  # for 5 minutes, and every read starts the 5 minutes again


def request(messages: list[MessageParam], *, system: str = SYSTEM, max_tokens: int = MAX_TOKENS,
            effort: str = "medium", output_format: dict | None = None,
            tools: list[dict] | None = None, tool_choice: dict | None = None,
            cache: Literal["system", "conversation"] | None = None, model: str = MODEL) -> dict:
    """cache="system": the tools and the system prompt will come again, with other messages.
    cache="conversation": the messages will come again too, with more behind them."""
    config = {"effort": effort}
    if output_format:
        config["format"] = output_format
    body = {"model": model, "max_tokens": max_tokens, "system": system,
            "messages": messages, "output_config": config}
    if tools:
        body["tools"] = tools
    if tool_choice:
        body["tool_choice"] = tool_choice
    if cache not in (None, "system", "conversation"):
        raise ValueError(f"cache={cache!r}")  # a typing error would only show on the bill
    if cache:
        body["system"] = [{"type": "text", "text": system, "cache_control": CACHED}]
    if cache == "conversation":
        body["cache_control"] = CACHED  # the API puts it on the last block, so it moves along
    return body


@contextmanager
def watched(body: dict, prompt: str, release: str | None = None):
    """The SDK makes a span for its call, with the tokens and the stop reason. This one around it holds
    what the SDK cannot know: our prompt and our price. Gives a clock."""
    system, output = body["system"], body["output_config"].get("format")
    text = system if isinstance(system, str) else system[0]["text"]
    start = time.monotonic()
    with span(f"ask {prompt}", {"gen_ai.prompt.name": prompt,
                                "gen_ai.prompt.version": prompt_version(text, body.get("tools"), output),
                                "resolvedesk.release": release}):
        with log_failures(start):
            yield lambda: time.monotonic() - start


@contextmanager
def log_failures(start: float):
    try:
        yield
    except (anthropic.APIError, httpx2.TransportError) as e:  # the docs name both for a broken stream
        limit = f" limit={which_limit(e)}" if isinstance(e, anthropic.RateLimitError) else ""
        log.error("claude failed error=%s status=%s%s request_id=%s seconds=%.1f", type(e).__name__,
                  getattr(e, "status_code", None), limit, getattr(e, "request_id", None), time.monotonic() - start)
        raise


def message(msg: Message) -> Message:
    if not isinstance(msg, Message):
        raise anthropic.APIConnectionError(message="the reply was not JSON from the API", request=None)
    return msg


def call_claude(messages: list[MessageParam], prompt: str = "unnamed", **options) -> Message:
    with watched(body := request(messages, **options), prompt) as seconds:
        msg = message(client.messages.create(**body))
        record(msg, seconds())  # before the check: a cut-off answer costs money too
    return finished(msg)


# [release]
async def call_claude_async(client: AsyncAnthropic, messages: list[MessageParam], prompt: str = "unnamed",
                            release: str | None = None, **options) -> Message:
    """prompt: a name for people. release: version and fingerprint, such as "triage@v2 0123456789ab"."""
    with watched(body := request(messages, **options), prompt, release) as seconds:
        msg = message(await client.messages.create(**body))
        record(msg, seconds(), release)
    return finished(msg)
# [/release]


@asynccontextmanager
async def stream_claude(client: AsyncAnthropic, messages: list[MessageParam], prompt: str = "unnamed",
                        **options) -> AsyncIterator[AsyncMessageStream]:
    """Errors before the first event are raised here, on entry. The SDK repeats those requests, never a started stream."""
    with watched(body := request(messages, **options), prompt) as seconds:
        async with client.messages.stream(**body) as stream:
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


def record(msg: Message, seconds: float, release: str | None = None) -> None:
    usage, dollars = msg.usage, cost(msg.model, msg.usage)
    details = usage.output_tokens_details
    note({"resolvedesk.cost_usd": dollars and round(dollars, 8), "resolvedesk.model": msg.model})
    log.info("claude request_id=%s model=%s stop=%s in=%d cached=%d written=%d out=%d thinking=%d cost=%s seconds=%.1f%s",
             msg._request_id, msg.model, msg.stop_reason, all_input(usage), usage.cache_read_input_tokens or 0,
             usage.cache_creation_input_tokens or 0, usage.output_tokens, details.thinking_tokens if details else 0,
             "unknown" if dollars is None else f"${dollars:.6f}", seconds, f" prompt={release}" if release else "")


def ask(question: str, **options) -> str:
    return text_of(call_claude([{"role": "user", "content": question}], **options))


def explain(error: Exception) -> str:
    """A sentence for the customer. The details stay in the log."""
    match error:
        case Truncated():
            return "The answer was cut off, so we are not showing it."
        case Refused():
            return "The assistant cannot help with this request. A person will look at it."
        case anthropic.EnforcedSpendLimitReachedError():
            return "Something is wrong on our side. A person will look at it."
        case (anthropic.RateLimitError() | anthropic.InternalServerError() | anthropic.APIConnectionError()
              | ConnectionError() | TimeoutError()):
            return "The assistant is busy. Please try again in a minute."
        case _:
            return "Something is wrong on our side. A person will look at it."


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
