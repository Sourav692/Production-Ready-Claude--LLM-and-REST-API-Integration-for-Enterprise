import json
from collections.abc import Callable
from typing import TypeVar

from anthropic import AsyncAnthropic, transform_schema
from pydantic import BaseModel, ValidationError


T = TypeVar("T", bound=BaseModel)


class RepairFailed(Exception):
    pass


async def structured(
    client: AsyncAnthropic, model: str, system: str, text: str, schema: type[T],
    rules: Callable[[T], list[str]], max_attempts: int = 2,
) -> T:
    """Ask for JSON, check it, and send specific errors back for one repair."""
    messages = [{"role": "user", "content": text}]
    output = {"format": {"type": "json_schema", "schema": transform_schema(schema)}}
    errors: list[str] = []
    for _ in range(max_attempts):
        msg = await client.messages.create(
            model=model, max_tokens=4096, system=system,
            messages=messages, output_config=output,
        )
        if msg.stop_reason != "end_turn":
            raise RepairFailed(msg.stop_reason)  # more retries won't repair a cut-off
        raw = "".join(b.text for b in msg.content if b.type == "text")
        try:
            result = schema.model_validate_json(raw)
            errors = rules(result)
        except ValidationError as e:
            errors = [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]
        if not errors:
            return result
        messages += [
            {"role": "assistant", "content": msg.content},
            {"role": "user", "content": "Fix only these errors. Do not "
             "invent facts that are not in the ticket: " + json.dumps(errors)},
        ]
    raise RepairFailed("; ".join(errors))
