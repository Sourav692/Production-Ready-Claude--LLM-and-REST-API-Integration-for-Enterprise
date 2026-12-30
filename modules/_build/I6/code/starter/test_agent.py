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
# TODO step 2: write three tests.
#
# test_stops_at_max_turns: Claude asks for another order in every turn, and Limits(turns=3) ends it.
#   Check the reason, the number of requests to Claude, and the number of tool calls that were run.
#
# test_two_lookups_run_at_the_same_time: Claude asks for two orders in one answer.
#   Each lookup waits at an asyncio.Barrier(2) until the other one is there, for at most one second.
#   Check that no call failed, and that Claude gets both results, in its own order.
#
# test_a_cut_off_answer_runs_no_tool: the stop reason is max_tokens, although a tool call is in the answer.
#   Check that the tool did not run, and that Claude was not asked again.
# [/mine]
