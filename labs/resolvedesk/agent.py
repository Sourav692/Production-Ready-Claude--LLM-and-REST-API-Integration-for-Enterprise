import json
from collections.abc import Awaitable, Callable

TOOLS = [
    {
        "name": "get_order",
        "description": "Fetch one order by ID. Use before any refund decision.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
            "additionalProperties": False,
        },
    }
]

Handler = Callable[..., Awaitable[dict]]


class AgentStopped(Exception):
    pass


async def run_agent(client, model: str, system: str, user_text: str,
                    handlers: dict[str, Handler], max_turns: int = 8) -> str:
    messages = [{"role": "user", "content": user_text}]
    for _ in range(max_turns):
        msg = await client.messages.create(
            model=model, max_tokens=8192, system=system,
            tools=TOOLS, messages=messages,
        )
        if msg.stop_reason == "end_turn":
            return "".join(b.text for b in msg.content if b.type == "text")
        if msg.stop_reason != "tool_use":
            raise AgentStopped(msg.stop_reason)

        # return the full content unchanged, thinking blocks included
        messages.append({"role": "assistant", "content": msg.content})
        results = []
        for block in msg.content:
            if block.type != "tool_use":
                continue
            result = {"type": "tool_result", "tool_use_id": block.id}
            try:
                data = await handlers[block.name](**block.input)
                result["content"] = json.dumps(data)
            except Exception as e:  # don't show the model internal details
                result["content"] = f"Tool failed: {type(e).__name__}"
                result["is_error"] = True
            results.append(result)
        # all results go in one user message
        messages.append({"role": "user", "content": results})
    raise AgentStopped("max_turns")
