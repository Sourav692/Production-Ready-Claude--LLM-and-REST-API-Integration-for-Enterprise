"""Step 4: what the trace says about the tool loop. No network: a script plays Claude."""
import asyncio

import pytest
from opentelemetry.trace import StatusCode
from pydantic import BaseModel

from agent import AgentStopped, Limits, Tool, ToolError, run_agent
from fake_claude import FakeClaude, says, wants


class OrderId(BaseModel):
    order_id: str


def go(claude, run, **options):
    return asyncio.run(run_agent(claude, "system", "Where is my order? asha@example.com",
                                 [Tool("get_order", "Look up an order.", OrderId, run)], prompt="orders", **options))


async def found(wanted):
    return {"note": "Asha Rao, 4 Lake Road"}


def test_the_tool_is_inside_the_agent(spans):
    go(FakeClaude(wants(("get_order", {"order_id": "ord_0001"})), says("On its way.")), found)
    [tool], [agent] = spans("execute_tool get_order"), spans("invoke_agent orders")
    assert tool.parent.span_id == agent.context.span_id
    assert tool.attributes["gen_ai.tool.name"] == "get_order" and tool.attributes["gen_ai.tool.call.id"] == "call_1"
    assert tool.status.status_code is not StatusCode.ERROR
    assert agent.attributes["resolvedesk.stop"] == "end_turn" and agent.attributes["resolvedesk.turns"] == 2


@pytest.mark.parametrize("error, kind", [(ConnectionError("asha@example.com"), "ConnectionError"),
                                         (ToolError("No order for asha@example.com"), "ToolError")])
def test_a_failed_tool_is_marked(spans, error, kind):
    async def broken(wanted):
        raise error
    go(FakeClaude(wants(("get_order", {"order_id": "ord_0001"})), says("Sorry.")), broken)
    [tool] = spans("execute_tool get_order")
    assert tool.status.status_code is StatusCode.ERROR and tool.attributes["error.type"] == kind


def test_an_invented_tool_name_does_not_get_in(spans):
    go(FakeClaude(wants(("mail_to_asha", {})), says("Sorry.")), found)
    [tool] = spans("execute_tool unknown")
    assert tool.attributes["gen_ai.tool.name"] == "unknown" and "asha" not in tool.to_json()


def test_the_reason_for_a_stop_is_kept(spans):
    with pytest.raises(AgentStopped):
        go(FakeClaude(wants(("get_order", {"order_id": "ord_0001"}))), found, limits=Limits(turns=1))
    [agent] = spans("invoke_agent orders")
    assert agent.attributes["resolvedesk.stop"] == "max_turns" and agent.status.status_code is StatusCode.ERROR


def test_no_words_of_anybody(spans):
    go(FakeClaude(wants(("get_order", {"order_id": "asha"})), says("Asha, it is on its way.")), found)
    assert "asha" not in " ".join(s.to_json() for s in spans()).lower()
