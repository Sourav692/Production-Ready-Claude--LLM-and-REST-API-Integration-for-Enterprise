"""Step 4: what the trace says about a call to Claude. The real SDK talks to the mock and makes its own spans."""
import asyncio

import pytest
from anthropic import AsyncAnthropic
from opentelemetry.trace import SpanKind, StatusCode

import first_call
from first_call import Truncated, call_claude, call_claude_async, cost, last_message, stream_claude
from reliability import guard_claude

ASHA = [{"role": "user", "content": "I am asha@example.com and I was charged twice."}]
SDK, ATTEMPT = "anthropic.messages.create", "POST /v1/messages"


def child_of(span, spans) -> list:
    return [s for s in spans if s.parent and s.parent.span_id == span.context.span_id]


def test_our_span_knows_the_prompt_and_the_price(mock, spans):
    msg = call_claude(ASHA, prompt="triage")
    [ours] = spans("ask triage")
    assert ours.attributes["gen_ai.prompt.name"] == "triage" and len(ours.attributes["gen_ai.prompt.version"]) == 12
    assert ours.attributes["resolvedesk.cost_usd"] == pytest.approx(cost("claude-sonnet-5-6", msg.usage))


def test_the_span_of_the_sdk_is_inside_and_has_the_rest(mock, spans):
    msg = call_claude(ASHA, prompt="triage")
    [ours] = spans("ask triage")
    [sdk] = child_of(ours, spans())
    assert sdk.name == SDK
    assert sdk.attributes["gen_ai.usage.output_tokens"] == msg.usage.output_tokens
    assert sdk.attributes["anthropic.message.stop_reason"] == "end_turn"
    assert sdk.attributes["anthropic.request.id"] == msg._request_id
    assert not [name for name in ours.attributes if name.startswith("gen_ai.usage")]  # or a sum counts them twice


def test_another_prompt_has_another_version(mock, spans):
    call_claude(ASHA, prompt="triage")
    call_claude(ASHA, prompt="triage", system="Answer in one word.")
    call_claude(ASHA, prompt="triage", tools=[{"name": "get_order", "description": "Look up an order.", "input_schema": {
        "type": "object", "properties": {}, "additionalProperties": False}}])
    call_claude(ASHA, prompt="triage", output_format={"type": "json_schema", "schema": {
        "type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"], "additionalProperties": False}})
    assert len({s.attributes["gen_ai.prompt.version"] for s in spans("ask triage")}) == 4


def test_a_cut_off_answer_has_a_price_too(mock, spans):
    with pytest.raises(Truncated):
        call_claude(ASHA, max_tokens=20)
    [ours] = spans("ask unnamed")
    assert ours.attributes["resolvedesk.cost_usd"] > 0


def test_an_unknown_price_is_left_out(mock, spans, monkeypatch):
    monkeypatch.setattr(first_call, "PRICES", {})
    call_claude(ASHA)
    [ours] = spans("ask unnamed")
    assert "resolvedesk.cost_usd" not in ours.attributes


def test_every_attempt_has_a_span(mock, spans):
    mock.next = ["529"]

    async def go():
        async with AsyncAnthropic(max_retries=2, middleware=[guard_claude]) as client:
            await call_claude_async(client, ASHA, "triage")
    asyncio.run(go())
    [sdk] = spans(SDK)
    # the mock is a server in this process, so its own spans are in the list too
    first, second = [s for s in child_of(sdk, spans()) if s.kind is SpanKind.CLIENT]
    assert first.name == second.name == ATTEMPT
    assert [s.attributes["http.response.status_code"] for s in (first, second)] == [529, 200]
    assert first.status.status_code is StatusCode.ERROR and second.status.status_code is not StatusCode.ERROR
    assert first.attributes["anthropic.request.id"] != second.attributes["anthropic.request.id"]
    assert sdk.attributes["http.request.resend_count"] == 1
    assert len(spans("ask triage")) == 1


def test_a_failed_call_is_marked(mock, spans, claude):
    mock.next = ["529"]
    with pytest.raises(first_call.anthropic.APIStatusError):
        claude(lambda client: call_claude_async(client, ASHA, "triage"))
    [ours] = spans("ask triage")
    assert ours.status.status_code is StatusCode.ERROR and ours.attributes["error.type"] == "OverloadedError"
    assert "resolvedesk.cost_usd" not in ours.attributes


def test_a_stream_has_a_price(mock, spans, claude):
    async def read(client):
        async with stream_claude(client, ASHA, "reply") as stream:
            return await last_message(stream)
    msg = claude(read)
    [ours] = spans("ask reply")
    [sdk] = child_of(ours, spans())
    assert ours.attributes["resolvedesk.cost_usd"] == pytest.approx(cost("claude-sonnet-5-6", msg.usage))
    assert sdk.attributes["gen_ai.request.stream"] is True


def test_no_words_of_the_customer(mock, spans):
    msg = call_claude(ASHA)
    everything = " ".join(s.to_json() for s in spans())
    assert "asha" not in everything and first_call.text_of(msg) not in everything
