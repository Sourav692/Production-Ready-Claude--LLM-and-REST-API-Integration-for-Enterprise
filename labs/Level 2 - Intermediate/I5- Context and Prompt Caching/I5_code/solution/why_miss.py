"""Why did the cache miss? Compares fingerprints of two requests. They hold no text, so you may log them."""
import hashlib
import json


def parts(body: dict) -> list[tuple[str, object]]:
    """The request in the order of the cache. The first difference decides."""
    system = body.get("system") or []
    return [("model", body["model"]),
            *((f"tools.{i}", tool) for i, tool in enumerate(body.get("tools") or [])),
            ("end of tools", None),  # a longer list is a difference, even if its start is the same
            ("system", [{"type": "text", "text": system}] if isinstance(system, str) else system),
            ("settings", [body.get("output_config"), body.get("tool_choice"), body.get("thinking")]),
            *((f"messages.{i}", message) for i, message in enumerate(body["messages"]))]


def unmarked(value):
    """Without cache_control: the mark may move, and that is no change of the prompt."""
    if isinstance(value, dict):
        return {key: unmarked(item) for key, item in value.items() if key != "cache_control"}
    return [unmarked(item) for item in value] if isinstance(value, list) else value


def fingerprint(body: dict) -> list[tuple[str, str]]:
    body = json.loads(json.dumps(body, default=lambda block: block.to_dict()))  # blocks of an answer are objects
    return [(name, hashlib.sha256(json.dumps(unmarked(part)).encode()).hexdigest()[:12]) for name, part in parts(body)]


def first_change(before: list[tuple[str, str]], after: list[tuple[str, str]]) -> str | None:
    """The name of the first part that is different, or None. New messages at the end are not a change."""
    for old, new in zip(before, after):
        if old != new:
            return new[0] if new[0] != "end of tools" else old[0]
    return before[len(after)][0] if len(before) > len(after) else None
