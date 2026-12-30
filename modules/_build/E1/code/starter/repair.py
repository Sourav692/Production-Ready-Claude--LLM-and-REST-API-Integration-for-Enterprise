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
    dollars = cost(MODEL, msg.usage)  # TODO step 6: the price of the model that has answered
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
    try:
        result = schema.model_validate_json(raw)
    except ValidationError as e:
        # Only place and message. str(e) would also quote the customer.
        return None, [f"{'.'.join(map(str, x['loc'])) or 'output'}: {x['msg']}" for x in e.errors()]
    return result, rules(result)
# [/check]


# [structured]
class RepairFailed(Exception):
    """The last attempt had problems too."""


async def structured(client: AsyncAnthropic, system: str, content: str | list[dict], schema: type[T],
                     rules: Callable[[T], list[str]], max_attempts: int = 2, **options) -> T:
    messages = [{"role": "user", "content": content}]
    output_format = {"type": "json_schema", "schema": transform_schema(schema)}
    problems: list[str] = []
    for attempt in range(1, max_attempts + 1):
        try:
            msg = await call_claude_async(client, messages, system=system, output_format=output_format, **options)
        except ClaudeStopped as e:
            count(e.message, attempt)
            if e.reason != "schema_enforcement_failed":
                STATS["stopped"] += 1
                raise  # cut off or refused: the same request would usually end the same way
            problems = [e.reason]
            continue  # nothing to correct, so send the same request again
        count(msg, attempt)
        result, problems = check(text_of(msg), schema, rules)
        if not problems:
            STATS["repaired" if attempt > 1 else "first_try"] += 1
            return result
        log.warning("structured schema=%s attempt=%d problems=%s", schema.__name__, attempt, problems)
        messages += [{"role": "assistant", "content": msg.content},
                     {"role": "user", "content": "Correct only these problems and keep the rest. "
                      "Do not invent facts that are not in the input: " + json.dumps(problems)}]
    STATS["gave_up"] += 1
    raise RepairFailed("; ".join(problems))
# [/structured]
