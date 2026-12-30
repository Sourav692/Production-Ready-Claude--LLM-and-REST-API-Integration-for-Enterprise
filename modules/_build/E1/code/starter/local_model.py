"""A second provider: a small open model in Ollama, on a machine of our own.

Ollama has another request, another answer and other errors. This adapter translates all three, so that the code
behind the gateway only knows the Message of the Claude SDK."""
import json
import os

import httpx
from anthropic.types import Message

OLLAMA = "ollama/" + os.getenv("OLLAMA_MODEL", "gemma4:e2b")
CONTEXT = 8192  # tokens for prompt and answer. Without it, Ollama may take only 4096
STOPS = {"stop": "end_turn", "length": "max_tokens"}


class ProviderDown(ConnectionError):
    """A temporary failure of the second provider."""


class CannotDo(Exception):
    """The second provider cannot do this at all. Another attempt changes nothing."""


# [translate]
def text_only(message: dict) -> str:
    """The text of one message. It may hold plain dicts, or blocks from the SDK. Thinking blocks stay behind."""
    if isinstance(message["content"], str):
        return message["content"]
    blocks = [block if isinstance(block, dict) else block.model_dump() for block in message["content"]]
    if any(block["type"] not in ("text", "thinking") for block in blocks):
        raise CannotDo("only text")
    return "".join(block["text"] for block in blocks if block["type"] == "text")


def to_ollama(model: str, body: dict) -> dict:
    if body.get("tools"):
        raise CannotDo("no tools")
    # TODO step 5: build the request for POST /api/chat. Take the system text and text_only() of each message.
    # - A schema (see output_config) goes into "format", and as text behind the system prompt.
    # - CONTEXT minus one third of the bytes of all messages is the room for the answer. Under 500, raise CannotDo.
    # - "stream" and "think" are False. options are num_ctx and num_predict (the smaller one of room and max_tokens).
    raise CannotDo("not written yet")


def to_message(model: str, answer: dict) -> Message:
    msg = Message.model_validate({
        "id": "msg_local", "type": "message", "role": "assistant", "model": model,
        "content": [{"type": "text", "text": answer["message"]["content"]}],
        "stop_reason": STOPS[answer["done_reason"]], "stop_sequence": None,  # any other reason is a failure
        "usage": {"input_tokens": answer.get("prompt_eval_count", 0), "output_tokens": answer.get("eval_count", 0)}})
    msg._request_id = None
    return msg
# [/translate]


# [ask]
async def ask_local(http: httpx.AsyncClient, body: dict) -> Message:
    """body is a request for Claude, with one of our names for a local model."""
    model = body["model"]
    # TODO step 5: refuse a model that ends with "cloud". It would run on the servers of Ollama
    try:
        answer = await http.post("/api/chat", json=to_ollama(model, body))
        # TODO step 5: 429 and everything from 500 on is ProviderDown. Any other status that is not 200 is CannotDo
        return to_message(model, answer.json())
    except httpx.TransportError as e:  # TODO step 5: an answer with another shape is a failure too
        raise ProviderDown(type(e).__name__) from e
# [/ask]
