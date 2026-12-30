"""A stand-in for Ollama, so that you need no download and no fast computer.

Start it:   python -m uvicorn mock_ollama:app --port 9005

It copies the shape of POST /api/chat. Like many small models, it is weaker: it gives every ticket priority 3."""
import json
import re

from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse

from mock_claude import answer, reply, tokens

app = FastAPI()
app.state.seen = []  # every request that arrived
app.state.next = []  # planned status codes, or "length" for an answer that is cut off
app.state.models = {"gemma4:e2b"}  # what somebody has pulled


@app.post("/api/chat")
async def chat(body: dict):
    app.state.seen.append(body)
    event = app.state.next.pop(0) if app.state.next else ""
    if event.isdigit():
        return JSONResponse({"error": "planned failure"}, int(event))
    if body.get("model") not in app.state.models:
        return JSONResponse({"error": f"model '{body.get('model')}' not found"}, 404)
    messages = [m for m in body["messages"] if m["role"] != "system"]
    if schema := body.get("format"):
        text = json.dumps(json.loads(answer(messages, schema, "")) | {"priority": 3})
    else:
        text = reply(messages)
    if event == "length":
        text = text[:20]
    whole = {"model": body["model"], "message": {"role": "assistant", "content": text}, "done": True,
             "done_reason": "length" if event == "length" else "stop",
             "prompt_eval_count": sum(tokens(m["content"]) for m in body["messages"]), "eval_count": tokens(text)}
    if body.get("stream", True):  # the default of the real API too: one JSON object for each piece
        pieces = [{"message": {"role": "assistant", "content": word}, "done": False} for word in re.findall(r"\S+\s*", text)]
        return StreamingResponse((json.dumps(piece) + "\n" for piece in [*pieces, whole]), media_type="application/x-ndjson")
    return whole
