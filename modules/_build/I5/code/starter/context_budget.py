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
    # TODO step 5: collect the text of the user messages. content is a string or a list of blocks, and only blocks of
    # the type "text" count. Return each ID once, in the order in which it appears.
    return []
# [/size]


# [fit]
async def fit_context(client: AsyncAnthropic, system: str, messages: list[MessageParam], limit: int,
                      tools: list[dict] | None = None, **options) -> list[MessageParam]:
    """The same messages, or a new and shorter conversation. Only between two questions of the customer."""
    # TODO step 5:
    # 1. Raise ValueError if the latest message holds a tool_result.
    # 2. Return messages if size() is not over the limit.
    # 3. Raise TooLong if the latest message alone, with system and tools, is over the limit. Nothing is paid yet.
    # 4. Ask for the summary: the history plus SUMMARISE, with the same system, tools and options, and the cache for a
    #    conversation. Raise ClaudeStopped if the stop reason is not "end_turn".
    # 5. Build one user message: the summary with the order_ids() of the history, then the blocks of the latest message.
    # 6. Log the sizes, and raise TooLong if the result is still over the limit.
    return messages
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
