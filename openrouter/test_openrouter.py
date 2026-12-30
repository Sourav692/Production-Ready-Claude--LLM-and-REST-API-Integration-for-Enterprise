"""python -m pytest -q test_openrouter.py. Nothing leaves this computer: a stand-in plays OpenRouter."""
import asyncio
import json

import anthropic
import httpx2
import pytest

import openrouter

USAGE = {"input_tokens": 9, "output_tokens": 12, "cache_creation": None, "cache_read_input_tokens": None}
MESSAGE = {"id": "gen-1", "type": "message", "role": "assistant", "content": [{"type": "text", "text": "hello"}],
           "stop_reason": "end_turn", "stop_sequence": None, "usage": USAGE}
ASK = {"model": "claude-sonnet-5-6", "max_tokens": 10, "messages": [{"role": "user", "content": "Hello"}]}


def talk(answer, use, key="not-a-real-key"):
    """The real SDK -> the bridge -> answer(request), which plays OpenRouter."""
    seen = []

    async def run():
        def play(request):
            seen.append(request)
            return answer(request)

        app = openrouter.bridge("sk-or-made-up", httpx2.MockTransport(play))
        async with app.router.lifespan_context(app):
            http = httpx2.AsyncClient(transport=httpx2.ASGITransport(app))
            async with anthropic.AsyncAnthropic(api_key=key, base_url="http://bridge", max_retries=0, http_client=http) as client:
                return await use(client)

    try:
        return asyncio.run(run()), seen
    except anthropic.APIStatusError as e:
        return e, seen


def ok(request):
    return httpx2.Response(200, json={**MESSAGE, "model": json.loads(request.content)["model"]}, headers={"x-generation-id": "gen-1"})


@pytest.mark.parametrize("ours, theirs", [("claude-sonnet-5-6", "anthropic/claude-sonnet-5.6"),
                                          ("claude-haiku-5-5", "anthropic/claude-haiku-5.5"), ("claude-fable-5", "anthropic/claude-fable-5")])
def test_names_go_there_and_back(ours, theirs):
    assert openrouter.to_openrouter(ours) == theirs and openrouter.to_course(theirs) == ours


def test_other_spellings_of_a_name():
    assert openrouter.to_course("anthropic/claude-sonnet-5.6-20261201") == "claude-sonnet-5-6"
    assert openrouter.to_course("anthropic/claude-5.6-sonnet-20261201") == "claude-sonnet-5-6"
    assert openrouter.to_course("openai/gpt-x") == "openai/gpt-x" == openrouter.to_openrouter("openai/gpt-x")


def test_the_key_goes_only_to_openrouter():
    msg, [sent] = talk(ok, lambda client: client.messages.create(**ASK))
    assert msg.model == "claude-sonnet-5-6" and msg._request_id == "gen-1"
    assert str(sent.url) == "https://openrouter.ai/api/v1/messages" and sent.headers["authorization"] == "Bearer sk-or-made-up"
    assert "x-api-key" not in sent.headers and json.loads(sent.content) == {
        **ASK, "model": "anthropic/claude-sonnet-5.6", "provider": {"only": ["anthropic"]}}


def test_a_stream_gets_the_name_and_keeps_every_letter():
    text = "caf\u00e9 \u2028 anthropic/claude-sonnet-5.6"

    def stream(request):
        start = {**MESSAGE, "model": "anthropic/claude-sonnet-5.6", "content": [], "stop_reason": None}
        events = [{"type": "message_start", "message": start},
                  {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                  {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
                  {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 12}},
                  {"type": "message_stop"}]
        raw = ": OPENROUTER PROCESSING\n\n" + "".join(f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n" for e in events)

        async def crumbs():
            for i in range(0, len(raw.encode()), 7):
                yield raw.encode()[i:i + 7]
        return httpx2.Response(200, content=crumbs(), headers={"content-type": "text/event-stream"})

    async def use(client):
        async with client.messages.stream(**ASK) as s:
            return await s.get_final_message()

    msg, _ = talk(stream, use)
    assert msg.model == "claude-sonnet-5-6" and msg.content[0].text == text and msg.stop_reason == "end_turn"


@pytest.mark.parametrize("status, kind", [(401, anthropic.AuthenticationError), (402, anthropic.APIStatusError),
                                          (429, anthropic.RateLimitError), (503, anthropic.InternalServerError)])
def test_errors_keep_their_status(status, kind):
    e, _ = talk(lambda _: httpx2.Response(status, json={"error": {"code": status, "message": "no"}}, headers={"retry-after": "3"}),
                lambda client: client.messages.create(**ASK))
    assert isinstance(e, kind) and e.status_code == status and e.response.headers["retry-after"] == "3"


def test_no_connection_is_a_502():
    def down(request):
        raise httpx2.ConnectError("down")
    e, _ = talk(down, lambda client: client.messages.create(**ASK))
    assert e.status_code == 502


def test_what_the_bridge_refuses_never_reaches_openrouter():
    e, seen = talk(ok, lambda client: client.messages.create(**ASK), key="another")
    assert e.status_code == 401 and not seen
    e, seen = talk(ok, lambda client: client.messages.create(**ASK, inference_geo="us"))
    assert e.status_code == 400 and not seen
    e, seen = talk(ok, lambda client: client.messages.batches.retrieve("batch_1"))
    assert e.status_code == 404 and not seen
    e, seen = talk(ok, lambda client: client.messages.count_tokens(model=ASK["model"], messages=ASK["messages"]))
    assert e.status_code == 404 and not seen


def test_where_the_key_comes_from(tmp_path, monkeypatch):
    monkeypatch.setattr(openrouter, "__file__", str(tmp_path / "openrouter.py"))
    monkeypatch.setattr(openrouter.getpass, "getpass", lambda _: " typed ")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert openrouter.find_key() == "typed"
    (tmp_path / ".env").write_text('# mine\nOPENROUTER_API_KEY="from-file"\n')
    assert openrouter.find_key() == "from-file"
    monkeypatch.setenv("OPENROUTER_API_KEY", "from-terminal")
    assert openrouter.find_key() == "from-terminal"
