"""Step 6: every call says which model has answered, and is paid at the price of that model."""
import pytest
from pydantic import BaseModel

import repair
from agent import Tool, run_agent
from fake_claude import FakeClaude, says, wants
from first_call import call_claude_async, cost
from triage import triage

SONNET, OPUS = "claude-sonnet-5-6", "claude-opus-5-6"
TICKET = "Order ord_0001 was charged twice."


class Nothing(BaseModel):
    pass


async def look(_):
    return {"status": "shipped"}

TOOL = Tool("look", "Looks.", Nothing, look)


def test_the_span_and_the_log_name_the_model_that_answered(through, mock, spans, caplog):
    caplog.set_level("INFO", "claude")
    mock.down = {SONNET}
    msg = through(lambda gate: call_claude_async(gate, [{"role": "user", "content": TICKET}], prompt="test"))
    facts = spans("ask test")[0].attributes
    assert facts["resolvedesk.model"] == OPUS
    assert facts["resolvedesk.cost_usd"] == pytest.approx(cost(OPUS, msg.usage))
    assert f"model={OPUS}" in caplog.text


def test_the_statistics_use_the_price_of_the_fallback(through, mock):
    repair.STATS.clear()
    mock.down = {SONNET}
    through(lambda gate: triage(gate, TICKET))
    paid = through.db.execute("SELECT sum(dollars) FROM spend").fetchone()[0]
    assert repair.STATS["dollars"] == pytest.approx(paid)


def test_the_limit_of_an_agent_uses_the_price_of_the_fallback():
    import asyncio
    reply = says("Done.").model_copy(update={"model": OPUS})
    run = asyncio.run(run_agent(FakeClaude(reply), "s", "q", []))
    assert run.dollars == pytest.approx(cost(OPUS, reply.usage))


def test_a_loop_that_began_with_the_fallback_ends_with_it():
    import asyncio
    first = wants(("look", {})).model_copy(update={"model": OPUS})
    claude = FakeClaude(first, says("Done."))
    asyncio.run(run_agent(claude, "s", "q", [TOOL]))
    assert [body["model"] for body in claude.requests] == [SONNET, OPUS]


def test_a_loop_does_not_move_when_the_first_model_is_back(through, mock):
    """The model that answered first gets the results of the tools too, although the other one works again."""
    async def back(_):
        mock.down = set()
        return {"status": "shipped"}
    mock.down = {SONNET}

    class Order(BaseModel):
        order_id: str
    tool = Tool("get_order", "Looks.", Order, back)
    through(lambda gate: run_agent(gate, "s", "Where is ord_0001?", [tool]))
    assert [body["model"] for body in mock.seen] == [SONNET, OPUS, OPUS]


def test_the_trace_tool_shows_both():
    from show_trace import Span, facts
    line = facts(Span("t", "s", None, "ask", "app", 0, 1, False,
                      {"resolvedesk.model": OPUS, "resolvedesk.fallback": f"{SONNET}: 529"}))
    assert f"model={OPUS}" in line and f"instead_of={SONNET}: 529" in line


def test_the_local_model_costs_no_dollars(through, mock, caplog):
    caplog.set_level("INFO", "claude")
    mock.down = {SONNET, OPUS}
    msg = through(lambda gate: call_claude_async(gate, [{"role": "user", "content": TICKET}]))
    assert msg.model == "ollama/gemma4:e2b" and "cost=$0.000000" in caplog.text
