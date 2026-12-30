"""Step 5: a second provider that speaks another language."""
import json

import httpx
import pytest

import gateway
from first_call import Truncated, call_claude_async
from local_model import CONTEXT, CannotDo, ProviderDown, ask_local, to_ollama
from triage import triage

SONNET, OPUS, LOCAL = "claude-sonnet-5-6", "claude-opus-5-6", "ollama/gemma4:e2b"
TICKET = "Order ord_0001 was charged twice. Please refund one payment."
BODY = {"model": LOCAL, "max_tokens": 1000, "system": "Be brief.", "output_config": {"effort": "low"},
        "messages": [{"role": "user", "content": "Hello"}]}


@pytest.fixture
def no_claude(mock):
    mock.down = {SONNET, OPUS}


def test_the_request_is_translated():
    sent = to_ollama(LOCAL, BODY)
    assert sent["model"] == "gemma4:e2b" and sent["stream"] is False
    assert sent["messages"] == [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Hello"}]
    assert sent["options"] == {"num_ctx": CONTEXT, "num_predict": 1000} and "format" not in sent


def test_the_cache_marker_and_the_thinking_stay_behind():
    body = BODY | {"system": [{"type": "text", "text": "Be brief.", "cache_control": {"type": "ephemeral"}}],
                   "messages": [{"role": "assistant", "content": [{"type": "thinking", "thinking": "", "signature": "x"},
                                                                  {"type": "text", "text": "Hi"}]}]}
    assert to_ollama(LOCAL, body)["messages"] == [{"role": "system", "content": "Be brief."},
                                                  {"role": "assistant", "content": "Hi"}]


def test_the_schema_goes_into_format_and_into_the_prompt():
    schema = {"type": "object", "properties": {"category": {"type": "string"}}}
    sent = to_ollama(LOCAL, BODY | {"output_config": {"format": {"type": "json_schema", "schema": schema}}})
    assert sent["format"] == schema and json.dumps(schema) in sent["messages"][0]["content"]
    assert sent["messages"][0]["content"].startswith("Be brief.")


@pytest.mark.parametrize("change", [
    {"tools": [{"name": "get_order"}]}, {"messages": [{"role": "user", "content": "x" * 3 * CONTEXT}]},
    {"messages": [{"role": "user", "content": [{"type": "image", "source": {}}]}]}])
def test_what_it_cannot_do_is_said_before_anything_is_sent(change):
    with pytest.raises(CannotDo):
        to_ollama(LOCAL, BODY | change)


def test_triage_works_without_claude(through, ollama, no_claude):
    labels = through(lambda gate: triage(gate, TICKET))
    assert labels.category.value == "billing" and labels.order_id == "ord_0001"
    assert labels.priority == 3  # Claude says 2: a small model is weaker
    assert len(ollama.seen) == 1


def test_an_agent_with_tools_does_not_go_to_the_local_model(through, ollama, no_claude):
    tools = [{"name": "get_order", "description": "x", "input_schema": {"type": "object", "properties": {}}}]

    async def work(gate):
        for _ in range(5):
            gate.breakers[LOCAL].record(False)
        through.clock.now += 30
        with pytest.raises(gateway.anthropic.InternalServerError):
            await call_claude_async(gate, BODY["messages"], tools=tools)
        return gate.breakers[LOCAL].open_until
    assert through(work) and ollama.seen == []  # nobody asked the local model, so nobody knows that it is well


def test_an_answer_that_is_cut_off_is_not_used(through, ollama, no_claude):
    ollama.next = ["length"]
    with pytest.raises(Truncated):
        through(lambda gate: call_claude_async(gate, BODY["messages"]))


def local(answer) -> object:
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://local") as http:
            return await ask_local(http, BODY)
    import asyncio
    return asyncio.run(go())


@pytest.mark.parametrize("answer", [
    httpx.Response(503), httpx.Response(429), httpx.Response(500), httpx.Response(200, text="<h1>proxy</h1>"),
    httpx.Response(200, json={"message": {}}),
    httpx.Response(200, json={"message": {"content": "Hi"}, "done": True, "done_reason": "something new"})])
def test_a_strange_answer_is_a_failure_of_the_provider(answer):
    with pytest.raises(ProviderDown):
        local(lambda request: answer)


def test_nobody_listens():
    def refuse(request):
        raise httpx.ConnectError("refused")
    with pytest.raises(ProviderDown):
        local(refuse)


def test_a_model_that_nobody_has_pulled_is_our_mistake():
    with pytest.raises(CannotDo, match="404"):
        local(lambda request: httpx.Response(404, json={"error": "not found"}))


def test_a_cloud_model_is_not_a_local_model(through, ollama, no_claude):
    cloud = "ollama/gemma4:31b-cloud"
    with pytest.raises(gateway.anthropic.InternalServerError):
        through(lambda gate: call_claude_async(gate, BODY["messages"]), route=(SONNET, OPUS, cloud))
    assert ollama.seen == []
