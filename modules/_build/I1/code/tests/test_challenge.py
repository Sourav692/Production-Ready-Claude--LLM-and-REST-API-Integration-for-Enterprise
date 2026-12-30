"""Challenge: runner_agent.ask(), the same agent on the SDK's tool runner."""
import asyncio
import json

import pytest
from anthropic import AsyncAnthropic

from agent import BROKEN, AgentStopped, Limits
from crm_client import CRMClient
from token_client import orders_http

runner_agent = pytest.importorskip("runner_agent")


def go(orders, question="Which was more expensive, ord_0001 or ord_0021?", **options):
    async def main():
        async with AsyncAnthropic(timeout=5, max_retries=0) as client, orders_http(orders[1]) as http:
            async with asyncio.timeout(8):
                return await runner_agent.ask(client, CRMClient(http), "cust_001", question, **options)
    return asyncio.run(main())


def told(mock, n=1):
    return mock.seen[n]["messages"][-1]["content"][0]


def test_challenge_same_answer_with_the_runner(orders, mock):
    run = go(orders)
    assert "ord_0021 was more expensive" in run.text
    assert (run.turns, len(run.calls)) == (2, 2) and run.dollars > 0
    assert all("thread" not in body and all(t["strict"] for t in body["tools"]) for body in mock.seen)


def test_challenge_only_own_orders(orders, mock):
    assert "cannot find" in go(orders, "Where is ord_0002?").text
    assert told(mock)["is_error"] is True and "no order ord_0002" in json.dumps(told(mock))


def test_challenge_claude_does_not_see_internal_errors(orders, mock, monkeypatch):
    async def broken(self, order_id):
        raise RuntimeError("db password leaked here")

    monkeypatch.setattr(CRMClient, "get_order", broken)
    go(orders)
    assert "password" not in json.dumps(mock.seen) and "RuntimeError" not in json.dumps(mock.seen)
    assert BROKEN in json.dumps(told(mock))


def test_challenge_bad_input_names_the_field(orders, mock):
    mock.next = ["bad_input"]
    assert "ord_0021" in go(orders).text and "order_id" in json.dumps(told(mock))


@pytest.mark.parametrize("events, limits, reason", [
    (["wander"] * 20, {"turns": 4}, "max_turns"), (["loop"] * 20, {}, "repeated_call"),
    (["wander"] * 20, {"dollars": 0.004}, "max_dollars"), (["slow"], {"seconds": 0.2}, "max_seconds"),
    (["cut_off_call"], {}, "max_tokens"), (["refusal"], {}, "refusal")])
def test_challenge_same_limits(orders, mock, events, limits, reason):
    mock.next = events
    with pytest.raises(AgentStopped) as e:
        go(orders, limits=Limits(**limits))
    assert e.value.reason == reason
