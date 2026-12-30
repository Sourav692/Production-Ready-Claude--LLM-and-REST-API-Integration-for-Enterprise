"""A bridge from the course programs to OpenRouter. It runs in the place of the mock of Claude, and costs money.

Start it:      python openrouter.py        (it asks for your key, and nobody sees what you type)
Use it:        ANTHROPIC_BASE_URL=http://127.0.0.1:9006 and ANTHROPIC_API_KEY=not-a-real-key in the lab's terminal

Your key stays in this program. The course programs keep their own names for the models, so prices and limits work:
claude-sonnet-5-6 goes out as anthropic/claude-sonnet-5.6, and comes back as claude-sonnet-5-6.

The key comes from OPENROUTER_API_KEY, or from a file .env next to this program, or from your keyboard."""
import getpass
import json
import os
import re
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx2
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

URL, PORT = "https://openrouter.ai/api", 9006
# OpenRouter can run Claude at several companies. Some do not keep an answer to a schema, so we always take the same one.
HOST = {"only": ["anthropic"]}
LAB_KEY = "not-a-real-key"  # a web page in your browser cannot send it, so it cannot spend your money
SEND_ON = ("anthropic-version", "anthropic-beta")
GIVE_BACK = ("request-id", "retry-after", "x-should-retry")
NAME = re.compile(r"claude-(\d+(?:-\d+)*)-([a-z]+)")  # claude-5-6-sonnet, the other order of the same name


def to_openrouter(model: str) -> str:
    """claude-sonnet-5-6 -> anthropic/claude-sonnet-5.6. A name with a slash is already one of OpenRouter."""
    return model if "/" in model else "anthropic/" + re.sub(r"(\d)-(\d{1,2})$", r"\1.\2", model)


def to_course(model: str) -> str:
    """The way back, also with a date at the end. A model that is not Claude keeps its name, and so has no price."""
    if not model.startswith("anthropic/"):
        return model
    name = re.sub(r"-\d{8}$", "", model.removeprefix("anthropic/")).replace(".", "-")
    return NAME.sub(r"claude-\2-\1", name) if NAME.fullmatch(name) else name


def problem(status: int, message: str, kind: str = "invalid_request_error", headers: dict | None = None) -> JSONResponse:
    return JSONResponse({"type": "error", "error": {"type": kind, "message": message}}, status, headers)


def renamed(line: bytes) -> bytes:
    """One line of a stream. Only message_start holds the name of the model."""
    if not line.startswith(b"data:") or b"message_start" not in line:
        return line
    event = json.loads(line[5:])
    if event.get("type") == "message_start":
        event["message"]["model"] = to_course(event["message"]["model"])
    return b"data: " + json.dumps(event).encode()


async def lines(reply: httpx2.Response) -> AsyncIterator[bytes]:
    try:
        rest = b""
        async for part in reply.aiter_bytes():
            *full, rest = (rest + part).split(b"\n")
            for line in full:
                yield renamed(line) + b"\n"
        if rest:
            yield renamed(rest)
    finally:
        await reply.aclose()


def bridge(key: str, transport: httpx2.AsyncBaseTransport | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {key}"}, transport=transport,
                                      timeout=httpx2.Timeout(600, connect=10)) as http:
            app.state.http = http
            yield

    app = FastAPI(lifespan=lifespan)

    @app.get("/")
    async def hello() -> dict:
        return {"bridge": "openrouter"}

    @app.post("/v1/messages")
    async def messages(request: Request) -> Response:
        if LAB_KEY not in (request.headers.get("x-api-key"), request.headers.get("authorization", "").removeprefix("Bearer ")):
            return problem(401, f"set ANTHROPIC_API_KEY={LAB_KEY} in this terminal", "authentication_error")
        try:
            body = await request.json()
            body["model"] = to_openrouter(asked := body["model"])
        except (ValueError, KeyError, TypeError):
            return problem(400, "the body needs JSON with a model")
        if body.get("inference_geo", "global") != "global":  # OpenRouter does not have this setting
            return problem(400, "this bridge cannot promise where a request runs, so inference_geo is refused")
        if body["model"].startswith("anthropic/"):
            body["provider"] = HOST
        headers = {name: request.headers[name] for name in SEND_ON if name in request.headers}
        try:
            reply = await request.app.state.http.send(request.app.state.http.build_request(
                "POST", URL + request.url.path, params=request.url.query, json=body, headers=headers), stream=True)
            back = {name: reply.headers[name] for name in GIVE_BACK if name in reply.headers}
            if "request-id" not in back and "x-generation-id" in reply.headers:
                back["request-id"] = reply.headers["x-generation-id"]  # the name of this call at OpenRouter
            print(f"{request.url.path} {asked} -> {body['model']}: {reply.status_code}", flush=True)
            if reply.status_code == 200 and "event-stream" in reply.headers.get("content-type", ""):
                return StreamingResponse(lines(reply), media_type="text/event-stream", headers=back)
            text = await reply.aread()
            await reply.aclose()
        except httpx2.TransportError as e:
            return problem(502, f"no answer from OpenRouter: {type(e).__name__}", "api_error")
        try:
            answer = json.loads(text)
        except ValueError:
            return Response(text, reply.status_code, back, reply.headers.get("content-type"))
        if isinstance(answer, dict) and isinstance(answer.get("model"), str):
            answer["model"] = to_course(answer["model"])
        if reply.status_code >= 400 and isinstance(answer, dict) and answer.get("type") != "error":
            error = answer.get("error")
            return problem(reply.status_code, str(error.get("message") if isinstance(error, dict) else error), "api_error", back)
        return JSONResponse(answer, reply.status_code, back)

    @app.api_route("/v1/{path:path}", methods=["GET", "POST"])
    async def others(path: str) -> Response:
        return problem(404, f"OpenRouter has no /v1/{path} like the one of Claude. Use the mock for this lab", "not_found_error")

    return app


def find_key() -> str:
    if key := os.getenv("OPENROUTER_API_KEY", "").strip():
        return key
    file = Path(__file__).with_name(".env")
    for line in file.read_text(encoding="utf-8-sig").splitlines() if file.exists() else ():
        name, _, value = line.strip().removeprefix("export ").partition("=")
        if name.strip() == "OPENROUTER_API_KEY" and value.strip(" \"'"):
            return value.strip(" \"'")
    return getpass.getpass("OpenRouter key (you will not see it): ").strip()


def check(key: str) -> str:
    """One free request. Without a working key, we stop before anything starts."""
    try:
        reply = httpx2.get(f"{URL}/v1/key", headers={"Authorization": f"Bearer {key}"}, timeout=20)
        if reply.status_code != 200:
            sys.exit(f"OpenRouter did not accept the key: status {reply.status_code}")
        left = reply.json()["data"].get("limit_remaining")
    except (httpx2.HTTPError, ValueError, KeyError, UnicodeError) as e:
        sys.exit(f"No answer from OpenRouter: {type(e).__name__}")
    return "This key has NO LIMIT. Set one at OpenRouter first." if left is None else f"This key can still spend ${left:.2f}."


if __name__ == "__main__":
    import uvicorn

    secret = find_key()
    if not secret:
        sys.exit("No key, so nothing was started")
    print(check(secret))
    print(f"OPENROUTER: every request costs money. The bridge is http://127.0.0.1:{PORT}. Ctrl+C stops it.", flush=True)
    uvicorn.run(bridge(secret), host="127.0.0.1", port=PORT, log_level="warning")
