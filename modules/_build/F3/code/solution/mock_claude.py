"""A stand-in for the Claude API, so that the lab costs nothing.

Start it:           python -m uvicorn mock_claude:app --port 9002
Plan its replies:   python mock_claude.py next 529 529

It copies the shape and the rules of the real Messages API. The answers are canned.
Token counts are rough guesses. Never use its numbers to plan real costs."""
import asyncio
import hashlib
import json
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
STOPS = {"refusal", "model_context_window_exceeded", "pause_turn"}
OTHERS = {"slow", "html", "empty", "spend_limit"}
numbers = count(1)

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
    if message := mistake(body):
        return problem(400, message)

    system, messages, limit = body.get("system", ""), body["messages"], body["max_tokens"]
    text = "" if event in ("refusal", "empty") else reply(messages)
    thinking = THINKING[body.get("output_config", {}).get("effort", "medium")]
    if event == "refusal":
        thinking = 0
    stop = event if event in STOPS else "end_turn"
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
        "usage": {"input_tokens": tokens(system + words(messages)) + sum(  # old thinking is input too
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
    request = urllib.request.Request("http://127.0.0.1:9002/mock/next", json.dumps(sys.argv[2:]).encode(),
                                     {"Content-Type": "application/json"})
    try:
        print(urllib.request.urlopen(request).read().decode())
    except urllib.error.HTTPError as e:
        sys.exit(e.read().decode())
