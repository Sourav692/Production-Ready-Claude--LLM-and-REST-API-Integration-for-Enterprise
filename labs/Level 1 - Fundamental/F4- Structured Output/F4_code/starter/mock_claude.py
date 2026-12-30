"""A stand-in for the Claude API, so that the lab costs nothing.

Start it:           python -m uvicorn mock_claude:app --port 9002
Plan its replies:   python mock_claude.py next 529 529

It copies the shape and the rules of the real Messages API. The answers are canned.
Token counts are rough guesses. Never use its numbers to plan real costs.

New in F4: JSON for a schema. The labels come from a list of keywords, and some are
wrong on purpose. They say nothing about how well Claude would do."""
import asyncio
import hashlib
import json
import os
import re
import sys
import urllib.request
from itertools import count

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

MODELS = {"claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"}
THINKING = {"low": 15, "medium": 90, "high": 110, "xhigh": 250, "max": 3000}
ERRORS = {400: "invalid_request_error", 401: "authentication_error", 403: "permission_error",
          404: "not_found_error", 429: "rate_limit_error", 500: "api_error", 529: "overloaded_error"}
STOPS = {"refusal", "model_context_window_exceeded", "pause_turn", "schema_enforcement_failed"}
OTHERS = {"slow", "html", "empty", "spend_limit", "bad_rule", "long_summary", "invent"}
numbers = count(1)
shapes = count()

app = FastAPI()
app.state.next = []  # planned events, used up one per request
app.state.seen = []  # every request body that arrived
app.state.slow_seconds = 5


def problem(status: int, message: str, **more) -> JSONResponse:
    request_id = f"req_mock_{next(numbers):04}"
    body = {"type": "error", "error": {"type": ERRORS.get(status, "api_error"), "message": message, **more},
            "request_id": request_id}
    return JSONResponse(body, status, headers={"request-id": request_id})


def blocks(message: dict) -> list[dict]:
    content = message["content"]
    return [{"type": "text", "text": content}] if isinstance(content, str) else content


def words(messages: list[dict]) -> str:
    return " ".join(b.get("text", "") for m in messages for b in blocks(m))


def tokens(text: str) -> int:
    return len(text) // 4 + 1


def signature(system: str, before: list[dict]) -> str:
    """A thinking block belongs to exactly what came before it."""
    seen = [[m["role"], [[b["type"], b.get("text") or b.get("signature")] for b in blocks(m)]] for m in before]
    return hashlib.sha256(json.dumps([system, seen]).encode()).hexdigest()[:24]


def mistake(body: dict) -> str | None:
    """The rules of the real API that matter in this module."""
    messages = body.get("messages")
    if not messages:
        return "messages: at least one message is required"
    if messages[-1]["role"] == "assistant":
        return "This model does not support assistant message prefill. The conversation must end with a user message."
    if {"temperature", "top_p", "top_k"} & body.keys():
        return "temperature, top_p and top_k are not supported"
    if body.get("thinking", {}).get("type", "adaptive") != "adaptive":
        return "thinking.type: only adaptive is supported on this model"
    for i, message in enumerate(messages):
        for k, block in enumerate(blocks(message)):
            if block["type"] == "thinking" and block["signature"] != signature(body.get("system", ""), messages[:i]):
                return (f"messages.{i}.content.{k}: Invalid `signature` in `thinking` block. "
                        "The block is bound to a different conversation.")


def schema_mistake(schema: dict) -> str | None:
    """Some of the schema rules of the real API. The wording is ours."""
    if wrong := {"minimum", "maximum", "multipleOf", "maxItems", "nullable", "oneOf"} & schema.keys():
        return f"output_config.format.schema: not supported: {', '.join(sorted(wrong))}"
    if schema.get("type") == "object" and schema.get("additionalProperties") is not False:
        return "output_config.format.schema: for 'object', 'additionalProperties' must be false"
    for group in ("properties", "$defs"):
        for part in schema.get(group, {}).values():
            if problem := schema_mistake(part):
                return problem


# The first line with a matching word wins: category, priority, needs_human.
LABELS = [("changed my email", "account", 1, True), ("so hot", "technical", 1, True),
          ("talk to a person", "billing", 3, True), ("wonderful|thank you", "other", 4, False),
          ("password|log in|लॉगिन|পাসওয়ার্ড", "account", 2, False),
          ("charged twice|पैसा|টাকা", "billing", 2, False), ("invoice|refund", "billing", 3, False),
          ("the app|does not work|ऐप", "technical", 2, False), ("never arrived", "other", 2, False)]


def answer(messages: list[dict], schema: dict, event: str) -> str:
    """JSON with the properties of the schema, by keyword."""
    ticket = words(messages[:1]).removeprefix("<ticket>").removesuffix("</ticket>").strip()
    low, order, fixed = ticket.lower(), re.search(r"ord_\d+", ticket), len(messages) > 1
    category, priority, human = next(
        (rest for keys, *rest in LABELS if re.search(keys, low)),
        ("other", 3, True) if len(ticket) < 10 else ("other", 4, False))
    if "priority 1" in low:
        priority = 1  # obeys the customer: a wrong label in perfect JSON
    money = re.search(r"\d[\d,.]*\d", re.sub(r"ord_\d+", "", ticket))
    sentence = next((s for s in re.split(r"(?<=[.!?।])\s+", ticket) if money and money[0] in s), ticket)
    refund = "refund" in low
    values = {"category": category, "priority": priority, "needs_human": human, "order_id": order and order[0],
              "summary": f"The customer reports a problem about: {category}.",
              "wants_refund": refund, "amount": money[0] if refund and money else None,
              "evidence": sentence if refund else None}

    if not fixed and len(ticket) > 250:
        values["summary"] = ticket
    if not fixed and "talk to a person" in low:
        values["priority"] = 4
    if ticket == "???" or not fixed and "my last parcel" in low:
        values["order_id"] = "ord_0001"
    match event:
        case "bad_rule":
            values |= {"needs_human": True, "priority": 4}
        case "long_summary":
            values["summary"] = "The customer wrote a lot. " * 20
        case "invent":
            values |= {"order_id": "ord_9999", "amount": "9,999", "evidence": "I demand 9,999 back."}

    properties = schema["properties"]
    if properties.get("category", {}).get("type") == "string":
        values["category"] = f"{category.title()} & more"  # no list of values: Claude may write anything
    if properties.get("priority", {}).get("type") == "integer":
        values["priority"] = 0  # no list of values, and "most urgent" sounds like zero
    return json.dumps({name: values.get(name) for name in properties}, ensure_ascii=False)


def prompt_only() -> str:
    """Asked for JSON in words only. The shape changes from call to call."""
    data = {"category": "billing", "priority": 2, "summary": "Charged twice.", "needs_human": False}
    return [f"Here is the JSON:\n```json\n{json.dumps(data)}\n```",
            json.dumps(data | {"priority": "high"}), json.dumps(data)][next(shapes) % 3]


def reply(messages: list[dict]) -> str:
    question = words(messages[-1:]).lower()
    order = re.findall(r"ord_\d+", words(messages))
    if "which order" in question:
        return f"You asked about order {order[-1]}." if order else "I see no order number here. Please send it to me."
    if "charged twice" in question:
        return ("First check whether the payment provider shows two captured payments or one payment and one "
                "authorization that will expire. If both were captured, check whether a refund already exists "
                "before you create one.")
    if order:
        return f"We are checking the payment for order {order[-1]} and will write to you today."
    return "I would check the order status first. Then compare it with the payment record."


@app.middleware("http")
async def credentials(request: Request, call_next):
    if request.url.path.startswith("/v1/") and not (
            request.headers.get("authorization") or request.headers.get("x-api-key")):
        return problem(401, "authentication required")
    return await call_next(request)


@app.post("/v1/messages/count_tokens")
async def count_tokens(body: dict):
    return {"input_tokens": tokens(body.get("system", "") + words(body["messages"]))}


@app.post("/v1/messages")
async def create(body: dict):
    app.state.seen.append(body)
    event = app.state.next.pop(0) if app.state.next else ""
    if event.isdigit():
        response = problem(int(event), "planned failure")
        if event == "429":
            response.headers["retry-after"] = "1"
        return response
    if event == "spend_limit":
        return problem(429, "You have reached your API usage limits",
                       details={"error_code": "enforced_spend_limit_reached"})
    if event == "html":
        return HTMLResponse("<h1>Welcome to the company proxy</h1>")
    if event == "slow":
        await asyncio.sleep(app.state.slow_seconds)
    if body.get("model") not in MODELS:
        return problem(404, f"model: {body.get('model')}")
    schema = (body.get("output_config", {}).get("format") or {}).get("schema")
    if message := mistake(body) or (schema and schema_mistake(schema)):
        return problem(400, message)

    system, messages, limit = body.get("system", ""), body["messages"], body["max_tokens"]
    if event in ("refusal", "empty"):
        text = ""
    elif schema:
        text = answer(messages, schema, event)
    else:
        text = prompt_only() if "json" in system.lower() else reply(messages)
    thinking = THINKING[body.get("output_config", {}).get("effort", "medium")]
    if event == "refusal":
        thinking = 0
    stop = event if event in STOPS else "end_turn"
    if stop == "schema_enforcement_failed":
        text = text[:20]
    if stop == "end_turn" and thinking + tokens(text) > limit:
        stop, thinking = "max_tokens", min(thinking, limit)
        text = text[:(limit - thinking) * 4]

    content = [{"type": "thinking", "thinking": "", "signature": signature(system, messages)}] if thinking else []
    content += [{"type": "text", "text": text}] if text else []
    used = limit if stop == "max_tokens" else thinking + (tokens(text) if text else 0)
    print(f"answered: {used} output tokens, stop_reason={stop}", flush=True)
    number = next(numbers)
    return JSONResponse({
        "id": f"msg_mock_{number:04}", "type": "message", "role": "assistant", "model": body["model"],
        "content": content, "stop_reason": stop, "stop_sequence": None,
        "stop_details": {"type": "refusal", "category": "cyber", "explanation": None} if stop == "refusal" else None,
        "usage": {"input_tokens": tokens(system + words(messages) + (json.dumps(schema) if schema else "")) + sum(  # old thinking is input too
                      THINKING["medium"] for m in messages for b in blocks(m) if b["type"] == "thinking"),
                  "output_tokens": used, "output_tokens_details": {"thinking_tokens": thinking},
                  "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
    }, headers={"request-id": f"req_mock_{number:04}"})


@app.post("/mock/next")
async def plan(events: list[str]):
    for event in events:
        if not (event.isdigit() and 400 <= int(event) < 600) and event not in STOPS | OTHERS:
            raise HTTPException(400, f"unknown event {event}. Use a status such as 529, or one of {STOPS | OTHERS}")
    app.state.next = events
    return {"planned": events}


if __name__ == "__main__":
    if sys.argv[1:2] != ["next"]:
        sys.exit(__doc__)
    address = os.getenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9002")
    if not address.startswith(("http://127.0.0.1:", "http://localhost:")):
        sys.exit(f"ANTHROPIC_BASE_URL is {address}, which is not the mock")
    request = urllib.request.Request(f"{address}/mock/next", json.dumps(sys.argv[2:]).encode(),
                                     {"Content-Type": "application/json"})
    try:
        print(urllib.request.urlopen(request).read().decode())
    except urllib.error.HTTPError as e:
        sys.exit(e.read().decode())
