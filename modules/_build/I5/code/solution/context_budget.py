"""Keep a conversation below a number of tokens that we choose, far below the limit of the model."""
import re

import anthropic
from anthropic import AsyncAnthropic
from anthropic.types import MessageParam

from first_call import MODEL, ClaudeStopped, call_claude_async, log, text_of

ORDER_ID = re.compile(r"\bord_[0-9]{4}\b")
SUMMARISE = """Summarise this conversation for a colleague who takes over: facts, decisions, promises, open questions.
Copy IDs, amounts and dates exactly. Do not add anything new. Do not call a tool. Use at most 200 words."""


class TooLong(ValueError):
    """The latest message does not fit, even without the conversation before it."""


# [size]
async def size(client: AsyncAnthropic, system: str, messages: list[MessageParam],
               tools: list[dict] | None = None) -> int:
    """Input tokens of the next request. The API counts them for free, and does not call the model."""
    count = await client.messages.count_tokens(model=MODEL, system=system, messages=messages,
                                               tools=tools or anthropic.omit)
    return count.input_tokens


def order_ids(messages: list[MessageParam]) -> list[str]:
    """The IDs that the customer has written, letter by letter. An older list in the first message is found too."""
    texts = [message["content"] if isinstance(message["content"], str) else
             " ".join(block["text"] for block in message["content"] if block["type"] == "text")
             for message in messages if message["role"] == "user"]
    return list(dict.fromkeys(ORDER_ID.findall(" ".join(texts))))
# [/size]


# [fit]
async def fit_context(client: AsyncAnthropic, system: str, messages: list[MessageParam], limit: int,
                      tools: list[dict] | None = None, **options) -> list[MessageParam]:
    """The same messages, or a new and shorter conversation. Only between two questions of the customer."""
    *history, latest = messages
    asked = latest["content"]
    if isinstance(asked, str):
        asked = [{"type": "text", "text": asked}]
    if any(block["type"] == "tool_result" for block in asked):
        raise ValueError("a tool call is still open")
    before = await size(client, system, messages, tools)
    if before <= limit:
        return messages
    if await size(client, system, [latest], tools) > limit:
        raise TooLong(f"the latest message needs more than {limit} tokens")

    msg = await call_claude_async(client, [*history, {"role": "user", "content": SUMMARISE}], system=system,
                                  tools=tools, cache="conversation", **options)
    if msg.stop_reason != "end_turn":  # a tool call instead of a summary
        raise ClaudeStopped("no summary", msg)
    notes = f"<earlier_conversation>\n{text_of(msg)}\n</earlier_conversation>"
    if ids := order_ids(history):
        notes += f"\nOrders that the customer has named, copied by our software: {', '.join(ids)}"
    fresh: list[MessageParam] = [{"role": "user", "content": [{"type": "text", "text": notes}, *asked]}]
    after = await size(client, system, fresh, tools)
    log.info("context shortened before=%d after=%d limit=%d", before, after, limit)
    if after > limit:
        raise TooLong(f"summary and latest message need more than {limit} tokens")
    return fresh
# [/fit]


# [chat]
class LongChat:
    """The Chat from F3 with a budget. The history only grows at its end, until a summary replaces all of it."""

    def __init__(self, client: AsyncAnthropic, system: str, limit: int):
        self.client, self.system, self.limit = client, system, limit
        self.messages: list[MessageParam] = []  # what Claude sees. The full text belongs into your database

    async def send(self, text: str, **options) -> str:
        messages: list[MessageParam] = [*self.messages, {"role": "user", "content": text}]
        try:
            messages = await fit_context(self.client, self.system, messages, self.limit, **options)
        except (ClaudeStopped, anthropic.APIError) as e:  # our limit is about money, so the customer still gets an answer
            log.warning("context not shortened cause=%s", type(e).__name__)
        msg = await call_claude_async(self.client, messages, system=self.system, cache="conversation", **options)
        self.messages = [*messages, {"role": "assistant", "content": msg.content}]  # unchanged, with the thinking blocks
        return text_of(msg)
# [/chat]
