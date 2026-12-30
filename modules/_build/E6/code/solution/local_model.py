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
    system = body["system"] if isinstance(body["system"], str) else body["system"][0]["text"]
    schema = (body["output_config"].get("format") or {}).get("schema")
    if schema:  # the docs of Ollama advise to show the schema in the prompt too
        system += "\nAnswer with JSON that fits this schema:\n" + json.dumps(schema)
    messages = [{"role": "system", "content": system},
                *({"role": m["role"], "content": text_only(m)} for m in body["messages"])]
    room = CONTEXT - sum(len(m["content"].encode()) for m in messages) // 3  # a rough guess, rather too high
    if room < 500:
        raise CannotDo("too long")
    return {"model": model.removeprefix("ollama/"), "messages": messages, "stream": False, "think": False,
            "options": {"num_ctx": CONTEXT, "num_predict": min(room, body["max_tokens"])},
            **({"format": schema} if schema else {})}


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
    if model.endswith("cloud"):  # such as gemma4:31b-cloud. Ollama would send the text to its own servers
        raise CannotDo("not a local model")
    try:
        answer = await http.post("/api/chat", json=to_ollama(model, body))
        if answer.status_code == 429 or answer.status_code >= 500:
            raise ProviderDown(f"status {answer.status_code}")
        if answer.status_code != 200:
            raise CannotDo(f"status {answer.status_code}")  # 404: nobody has pulled this model
        return to_message(model, answer.json())
    except (httpx.TransportError, ValueError, KeyError, TypeError) as e:
        raise ProviderDown(type(e).__name__) from e
# [/ask]
