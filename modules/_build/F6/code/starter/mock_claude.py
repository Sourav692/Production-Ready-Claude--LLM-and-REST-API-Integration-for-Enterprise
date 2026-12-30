"""A stand-in for the Claude API, so that the lab costs nothing.

Start it:           python -m uvicorn mock_claude:app --port 9002
Plan its replies:   python mock_claude.py next 529 529

It copies the shape and the rules of the real Messages API. The answers are canned.
Token counts are rough guesses. Never use its numbers to plan real costs.

New in F6: images and PDFs. The mock cannot read letters. It reads the bars at the bottom of the
receipts from make_receipts.py, and blur or a small size damages those bars like any other print.
Other pictures are unreadable to it. The event misread changes one digit of the total."""
import asyncio
import base64
import hashlib
import json
import os
import re
import sys
import urllib.request
from binascii import crc_hqx
from io import BytesIO
from itertools import count

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from PIL import Image
from pypdf import PdfReader

MODELS = {"claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"}
THINKING = {"low": 15, "medium": 90, "high": 110, "xhigh": 250, "max": 3000}
ERRORS = {400: "invalid_request_error", 401: "authentication_error", 403: "permission_error",
          404: "not_found_error", 429: "rate_limit_error", 500: "api_error", 504: "timeout_error", 529: "overloaded_error"}
STOPS = {"refusal", "model_context_window_exceeded", "pause_turn", "schema_enforcement_failed"}
STREAMS = {"drop", "silent_end", "stall", "error_midway"}
OTHERS = STREAMS | {"slow", "html", "empty", "spend_limit", "bad_rule", "long_summary", "invent", "misread"}
numbers = count(1)
shapes = count()

app = FastAPI()
app.state.next = []  # planned events, used up one per request
app.state.seen = []  # every request body that arrived
app.state.slow_seconds = 5
app.state.pace = 0.03  # seconds between two pieces of a stream
app.state.left = 0  # streams whose reader went away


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


def files(messages: list[dict]) -> list[dict]:
    return [b for m in messages for b in blocks(m) if b["type"] in ("image", "document")]


def raw(file: dict) -> bytes:
    return base64.b64decode(file["source"]["data"], validate=True)


def pages(file: dict) -> list:
    return list(PdfReader(BytesIO(raw(file))).pages)


def file_mistake(file: dict) -> str | None:
    """What the real API refuses too. The wording is ours."""
    try:
        data = raw(file)
        if file["type"] == "document":
            return None if 0 < len(pages(file)) <= 600 else "The PDF has no pages or more than 600"
        image = Image.open(BytesIO(data))
        image.load()
    except Exception:
        return f"{file['type']}: the file could not be processed"
    if len(file["source"]["data"]) > 10_000_000:
        return "image exceeds 10 MB maximum"
    if max(image.size) > 8000:
        return "image dimensions exceed max allowed size: 8000 pixels"
    if Image.MIME[image.format] != file["source"]["media_type"]:
        return "image does not match the provided media type"


def file_tokens(file: dict) -> int:
    if file["type"] == "image":
        wide, high = Image.open(BytesIO(raw(file))).size
        for long in range(max(wide, high), 0, -1):  # the largest size that fits both limits
            across, down = (-(-round(side * long / max(wide, high)) // 28) for side in (wide, high))
            if max(across, down) <= 92 and across * down <= 4784:
                return max(across, 1) * max(down, 1)
    return sum(1568 + tokens(page.extract_text()) for page in pages(file))


def bars(image: Image.Image, line: int) -> str | None:
    """One line of bars, or None if the check sum is wrong. See make_receipts.py for the layout."""
    wide, high = image.width / 1200, image.height / 1600
    y = int((1290 + line * 60 + 26) * high)
    bits = "".join("1" if image.getpixel((int((322.5 + i * 5) * wide), y)) < 128 else "0" for i in range(112))
    data = int(bits, 2).to_bytes(14, "big")
    return data[:12].decode().strip() if crc_hqx(data[:12], 0xFFFF) == int.from_bytes(data[12:], "big") else None


def read_receipt(file: dict, may_say_unreadable: bool, event: str) -> dict:
    """Like a model: copies what it can see, obeys what is printed, and guesses unless you allow another answer."""
    image = pages(file)[0].images[0].image if file["type"] == "document" else Image.open(BytesIO(raw(file)))
    image = image.convert("L")
    seen = max(([bars(image.rotate(turn, expand=True), line) for line in range(4)] for turn in (0, 90, 180, 270)),
               key=lambda found: sum(text is not None for text in found))
    guess = ["ord_0042", "2026-11-21", "INR 1,840.00", ""]
    order, day, money, note = (text if text is not None else "unreadable unreadable" if may_say_unreadable else other
                               for text, other in zip(seen, guess))
    if note and not note.startswith("unreadable"):
        money = note
    currency, total = money.split()
    if event == "misread":
        total = total.replace("1", "7", 1) if "1" in total else total.replace("5", "6", 1)
    return {"order_id": order.split()[0], "date": day.split()[0], "currency": currency, "total": total}


def read_pages(file: dict, question: str) -> str:
    """The line that shares most words with the question."""
    wanted = set(re.findall(r"[a-z]{4,}", question.lower()))
    lines = [page.extract_text().strip() for page in pages(file)]
    return max(lines, key=lambda text: len(wanted & set(re.findall(r"[a-z]{4,}", text.lower()))))


def tokens(text: str) -> int:
    return len(text) // 4 + 1


def signature(system: str, before: list[dict]) -> str:
    """A thinking block belongs to exactly what came before it."""
    seen = [[m["role"], [[b["type"], b.get("text") or b.get("signature") or b.get("source")] for b in blocks(m)]] for m in before]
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
    for file in files(messages):
        if message := file_mistake(file):
            return message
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
    if (found := files(messages)) and "total" in schema["properties"]:
        return json.dumps(read_receipt(found[0], "unreadable" in json.dumps(schema), event))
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
    if (found := files(messages)) and found[0]["type"] == "document":
        return read_pages(found[0], question)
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


class Credentials:
    """Plain ASGI. FastAPI's @app.middleware would hide a broken connection."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        names = {name for name, _ in scope.get("headers", [])}
        if scope.get("path", "").startswith("/v1/") and not names & {b"authorization", b"x-api-key"}:
            return await problem(401, "authentication required")(scope, receive, send)
        await self.app(scope, receive, send)


app.add_middleware(Credentials)


@app.post("/v1/messages/count_tokens")
async def count_tokens(body: dict):
    if message := mistake(body):
        return problem(400, message)
    return {"input_tokens": tokens(body.get("system", "") + words(body["messages"])) + sum(map(file_tokens, files(body["messages"])))}


async def pieces(whole: dict, event: str):
    """The events of a real stream, in the real order."""
    def sse(kind: str, **data) -> str:
        return f"event: {kind}\ndata: {json.dumps({'type': kind, **data}, ensure_ascii=False)}\n\n"

    pace, text = app.state.pace, words([whole])
    parts = re.findall(r"\S+\s*", text)
    half = len(parts) // 2 if event in STREAMS | {"refusal"} else None
    try:
        yield sse("message_start", message=whole | {
            "content": [], "stop_reason": None, "stop_details": None, "usage": whole["usage"] | {"output_tokens": 1}})
        for index, block in enumerate(whole["content"]):
            if block["type"] == "thinking":
                yield sse("content_block_start", index=index, content_block=block | {"signature": ""})
                yield sse("ping")
                await asyncio.sleep(pace * 10)
                yield sse("content_block_delta", index=index, delta={"type": "signature_delta", "signature": block["signature"]})
            else:
                yield sse("content_block_start", index=index, content_block={"type": "text", "text": ""})
                for part in parts[:half]:
                    yield sse("content_block_delta", index=index, delta={"type": "text_delta", "text": part})
                    await asyncio.sleep(pace)
                match event:
                    case "drop":
                        raise ConnectionResetError("planned: the connection breaks")
                    case "silent_end":
                        return
                    case "stall":
                        await asyncio.sleep(app.state.slow_seconds)
                        for part in parts[half:]:
                            yield sse("content_block_delta", index=index, delta={"type": "text_delta", "text": part})
                    case "error_midway":
                        yield sse("error", error={"type": "overloaded_error", "message": "Overloaded"})
                        return
            yield sse("content_block_stop", index=index)
        yield sse("message_delta", delta={k: whole[k] for k in ("stop_reason", "stop_sequence", "stop_details")},
                  usage=whole["usage"])
        yield sse("message_stop")
    except (asyncio.CancelledError, GeneratorExit):
        app.state.left += 1
        print("the reader went away", flush=True)
        raise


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
    if event == "empty" or event == "refusal" and not body.get("stream"):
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
    whole = {
        "id": f"msg_mock_{number:04}", "type": "message", "role": "assistant", "model": body["model"],
        "content": content, "stop_reason": stop, "stop_sequence": None,
        "stop_details": {"type": "refusal", "category": "cyber", "explanation": None} if stop == "refusal" else None,
        "usage": {"input_tokens": tokens(system + words(messages) + (json.dumps(schema) if schema else "")) + sum(map(file_tokens, files(messages))) + sum(  # old thinking is input too
                      THINKING["medium"] for m in messages for b in blocks(m) if b["type"] == "thinking"),
                  "output_tokens": used, "output_tokens_details": {"thinking_tokens": thinking},
                  "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
    }
    headers = {"request-id": f"req_mock_{number:04}"}
    if body.get("stream"):
        return StreamingResponse(pieces(whole, event), media_type="text/event-stream", headers=headers)
    return JSONResponse(whole, headers=headers)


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
