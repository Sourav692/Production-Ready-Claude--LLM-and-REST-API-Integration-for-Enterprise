"""Ask for JSON, check it, and ask for one correction."""
import json
from collections import Counter
from collections.abc import Callable
from typing import TypeVar

from anthropic import AsyncAnthropic, transform_schema
from anthropic.types import Message
from pydantic import BaseModel, ValidationError

from first_call import MODEL, ClaudeStopped, call_claude_async, cost, log, text_of

T = TypeVar("T", bound=BaseModel)

# [stats]
# Since the program started: first_try, repaired, gave_up, stopped, calls, dollars, extra_dollars.
STATS = Counter()


def count(msg: Message, attempt: int) -> None:
    dollars = cost(MODEL, msg.usage)
    if dollars is None:
        dollars = float("nan")  # one unknown price makes the whole sum unknown
    STATS["calls"] += 1
    STATS["dollars"] += dollars
    if attempt > 1:
        STATS["extra_dollars"] += dollars
# [/stats]


# [check]
def check(raw: str, schema: type[T], rules: Callable[[T], list[str]]) -> tuple[T | None, list[str]]:
    """The parsed answer and its problems. No problems means that you can use it."""
    # TODO step 5: return (None, problems) for a ValidationError, otherwise (result, rules(result)).
    # A problem is "place: message". Never use str(e), because it quotes the customer.
    return schema.model_validate_json(raw), []
# [/check]


# [structured]
class RepairFailed(Exception):
    """The last attempt had problems too."""


async def structured(client: AsyncAnthropic, system: str, text: str, schema: type[T],
                     rules: Callable[[T], list[str]], max_attempts: int = 2, **options) -> T:
    messages = [{"role": "user", "content": text}]
    output_format = {"type": "json_schema", "schema": transform_schema(schema)}
    # TODO step 5: at most max_attempts calls. After an answer with problems, log them, add the answer
    # and the problems to messages, and ask again. Keep STATS. After the last attempt raise RepairFailed.
    # TODO step 6: ClaudeStopped. Send the same request again only for schema_enforcement_failed.
    msg = await call_claude_async(client, messages, system=system, output_format=output_format, **options)
    count(msg, 1)
    result, problems = check(text_of(msg), schema, rules)
    return result
# [/structured]
