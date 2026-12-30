"""Unit tests for the tool loop. They need no network. Run them after every change: python -m pytest -q test_agent.py

Do they protect you? python break_it.py"""
import asyncio

import pytest
from pydantic import BaseModel

from agent import AgentStopped, Limits, Tool, run_agent
from fake_claude import FakeClaude, says, wants


class OrderId(BaseModel):
    order_id: str


def tool(run) -> Tool:
    return Tool("get_order", "Look up an order.", OrderId, run)


async def found(wanted: OrderId) -> dict:
    return {"order_id": wanted.order_id, "status": "shipped"}


def go(claude: FakeClaude, run=found, **options):
    return asyncio.run(run_agent(claude, "system", "Where is my order?", [tool(run)], **options))


def results(claude: FakeClaude, request: int) -> list[dict]:
    """The tool results in one request to Claude. Request 0 is the first."""
    return claude.requests[request]["messages"][-1]["content"]


def test_a_broken_tool_is_reported_without_the_cause():
    async def broken(wanted):
        raise ConnectionError("password=hunter2 refused by db-7")

    claude = FakeClaude(wants(("get_order", {"order_id": "ord_0001"})), says("I could not check it."))
    run = go(claude, broken)

    [result] = results(claude, 1)
    assert result["tool_use_id"] == "call_1" and result["is_error"] is True
    assert "hunter2" not in result["content"] and "db-7" not in result["content"]
    assert run.turns == 2


# [mine]
def test_stops_at_max_turns():
    claude = FakeClaude(*[wants(("get_order", {"order_id": f"ord_000{n}"})) for n in range(5)])
    with pytest.raises(AgentStopped) as stopped:
        go(claude, limits=Limits(turns=3))
    assert stopped.value.reason == "max_turns"
    assert len(claude.requests) == 3
    assert len(stopped.value.run.calls) == 2  # the last wish is not granted: nobody would read the result


def test_two_lookups_run_at_the_same_time():
    both = asyncio.Barrier(2)

    async def meet(wanted):
        async with asyncio.timeout(1):
            await both.wait()  # goes on only when the other lookup is here too
        return await found(wanted)

    claude = FakeClaude(wants(("get_order", {"order_id": "ord_0001"}), ("get_order", {"order_id": "ord_0002"})),
                        says("Both are on their way."))
    run = go(claude, meet)
    assert [call.error for call in run.calls] == [None, None]
    assert [r["tool_use_id"] for r in results(claude, 1)] == ["call_1", "call_2"]


def test_a_cut_off_answer_runs_no_tool():
    done = []

    async def remember(wanted):
        done.append(wanted.order_id)
        return {}

    claude = FakeClaude(wants(("get_order", {"order_id": "ord_0001"}), stop="max_tokens"), says("Too late."))
    with pytest.raises(AgentStopped) as stopped:
        go(claude, remember)
    assert stopped.value.reason == "max_tokens"
    assert done == [] and len(claude.requests) == 1
# [/mine]
