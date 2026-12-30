"""Steps 3 to 5: the loop, its limits and its errors. The real SDK, the mock of Claude, and simple fake tools."""
import asyncio
import json
import logging
import re
from types import SimpleNamespace

import anthropic
import pytest
from anthropic import AsyncAnthropic
from pydantic import BaseModel, Field

import agent
from agent import AgentStopped, Limits, Run, Tool, ToolError, run_agent


class GetIn(BaseModel):
    order_id: str = Field(pattern=r"^ord_[0-9]{4}$")


class ListIn(BaseModel):
    status: str


async def get_order(wanted):
    if wanted.order_id == "ord_0000":
        raise ToolError("This customer has no order ord_0000. Use list_orders to see the orders that exist.")
    return {"order_id": wanted.order_id, "status": "open", "amount_inr": int(wanted.order_id[4:])}


async def list_orders(wanted):
    return {"orders": [], "more_exist": False}


def tools(get=get_order):
    return [Tool("get_order", "Gets one.", GetIn, get), Tool("list_orders", "Lists all.", ListIn, list_orders)]


def go(question="Where is ord_0001?", given=None, **options):
    async def main():
        async with AsyncAnthropic(timeout=5, max_retries=0) as client:
            async with asyncio.timeout(6):  # an endless loop must not hang the tests
                return await run_agent(client, "system", question, given or tools(), **options)
    return asyncio.run(main())


def results(mock, n=-1):
    return mock.seen[n]["messages"][-1]["content"]


# Step 3: the loop
def test_loop_looks_up_and_answers(mock):
    run = go()
    assert "ord_0001 is open" in run.text
    assert (run.turns, [(c.name, c.input, c.error) for c in run.calls]) == (2, [("get_order", {"order_id": "ord_0001"}, None)])


def test_loop_without_a_tool_call_is_one_request(mock):
    run = go("Hello")
    assert run.text and run.turns == 1 and run.calls == []


def test_loop_returns_the_content_unchanged(mock):
    go()
    sent = mock.seen[1]["messages"]
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert [b["type"] for b in sent[1]["content"]] == ["thinking", "tool_use"]


def test_loop_puts_all_results_into_one_message(mock):
    go("Compare ord_0001 and ord_0002")
    calls = [b for b in mock.seen[1]["messages"][1]["content"] if b["type"] == "tool_use"]
    assert [r["type"] for r in results(mock)] == ["tool_result"] * 2
    assert [r["tool_use_id"] for r in results(mock)] == [c["id"] for c in calls]
    assert [json.loads(r["content"])["order_id"] for r in results(mock)] == ["ord_0001", "ord_0002"]


def test_loop_runs_the_tools_at_the_same_time(mock):
    waiting = set()

    async def both(wanted):
        waiting.add(wanted.order_id)
        async with asyncio.timeout(1):
            while len(waiting) < 2:  # each waits for the other
                await asyncio.sleep(0.01)
        return await get_order(wanted)

    assert [c.error for c in go("Compare ord_0001 and ord_0002", tools(both)).calls] == [None, None]


def test_loop_sends_the_same_tools_every_time(mock):
    go()
    assert mock.seen[0]["tools"] == mock.seen[1]["tools"] == [t.definition() for t in tools()]


def test_loop_can_forbid_parallel_calls(mock):
    run = go("Compare ord_0001 and ord_0002", tool_choice={"type": "auto", "disable_parallel_tool_use": True})
    assert run.turns == 3 and len(run.calls) == 2


@pytest.mark.parametrize("event, reason", [("cut_off_call", "max_tokens"), ("refusal", "refusal"), ("empty", "empty answer"),
                                           ("pause_turn", "pause_turn")])
def test_loop_never_runs_the_calls_of_an_unusable_reply(mock, event, reason):
    mock.next, started = [event], []

    async def get(wanted):
        started.append(wanted)

    with pytest.raises(AgentStopped) as e:
        go(given=tools(get))
    assert e.value.reason == reason and started == [] and len(mock.seen) == 1
    assert e.value.run.turns == 1 and e.value.run.dollars > 0  # it cost money too


def test_loop_asks_again_after_a_schema_failure(mock):
    mock.next = ["schema_enforcement_failed"]
    run = go()
    assert run.turns == 3 and "ord_0001" in run.text
    assert mock.seen[0]["messages"] == mock.seen[1]["messages"]


def test_loop_lets_api_errors_out(mock):
    mock.next = ["400"]
    with pytest.raises(anthropic.BadRequestError):
        go()


def test_loop_counts_the_money(mock, caplog):
    caplog.set_level(logging.INFO, "claude")
    run = go()
    logged = [float(x) for x in re.findall(r"claude request_id=.*cost=\$([\d.]+)", caplog.text)]
    assert len(logged) == 2 and run.dollars == pytest.approx(sum(logged), abs=1e-5)


# Step 4: the limits
def stopped(mock, events, **limits) -> AgentStopped:
    mock.next = events
    with pytest.raises(AgentStopped) as e:
        go(limits=Limits(**limits))
    return e.value


def test_limits_turns(mock):
    e = stopped(mock, ["wander"] * 20, turns=4)
    assert e.reason == "max_turns" and len(mock.seen) == 4
    assert len(e.run.calls) == 3  # nobody would read the results of the last round


def test_limits_turns_counts_schema_failures(mock):
    assert stopped(mock, ["schema_enforcement_failed"] * 20, turns=3).reason == "max_turns" and len(mock.seen) == 3


def test_limits_the_last_allowed_turn_may_answer(mock):
    assert go(limits=Limits(turns=2)).turns == 2


def test_limits_dollars(mock):
    e = stopped(mock, ["wander"] * 20, dollars=0.004, turns=20)
    assert e.reason == "max_dollars" and 0.004 <= e.run.dollars < 0.01


def test_limits_an_unknown_price_is_not_free(mock, monkeypatch):
    monkeypatch.setattr(agent, "MODEL", "new-model")
    assert stopped(mock, ["wander"] * 20).reason == "max_dollars"


def test_limits_repeated_calls(mock):
    e = stopped(mock, ["loop"] * 20)
    assert e.reason == "repeated_call" and len(e.run.calls) == 2


def test_limits_repeated_calls_in_one_reply():
    def block(**given):
        return SimpleNamespace(name="get_order", input=given)
    agent.check_limits(Run(), Limits(), [block(a=1, b=2), block(b=2, a=1), block(a=2, b=2)])
    with pytest.raises(AgentStopped):
        agent.check_limits(Run(), Limits(), [block(a=1, b=2), block(b=2, a=1), block(a=1, b=2)])


def test_limits_seconds_while_claude_thinks(mock):
    e = stopped(mock, ["slow"], seconds=0.2)
    assert e.reason == "max_seconds"


def test_limits_seconds_while_a_tool_runs(mock):
    async def hang(wanted):
        await asyncio.sleep(3)

    with pytest.raises(AgentStopped) as e:
        go(given=tools(hang), limits=Limits(seconds=0.3))
    assert e.value.reason == "max_seconds" and e.value.run.turns == 1


def test_limits_leave_one_log_line(mock, caplog):
    caplog.set_level(logging.INFO, "claude")
    go()
    stopped(mock, ["loop"] * 20)
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("agent ")]
    assert len(lines) == 2 and "stop=end_turn turns=2" in lines[0] and "stop=repeated_call turns=3" in lines[1]


# Step 5: the errors
def test_errors_unknown_tool(mock):
    mock.next = ["unknown_tool"]
    run = go()
    told = results(mock, 1)[0]
    assert told["is_error"] is True and "get_order" in told["content"] and "list_orders" in told["content"]
    assert "ord_0001 is open" in run.text and run.calls[0].error == told["content"]


def test_errors_bad_input_is_not_run(mock):
    mock.next, started = ["bad_input"], []

    async def get(wanted):
        started.append(wanted.order_id)
        return await get_order(wanted)

    run = go(given=tools(get))
    told = results(mock, 1)[0]
    assert told["is_error"] is True and "order_id" in told["content"]
    assert started == ["ord_0001"] and "ord_0001 is open" in run.text


def test_errors_a_tool_that_hangs(mock, monkeypatch):
    monkeypatch.setattr(agent, "TOOL_SECONDS", 0.1)

    async def hang(wanted):
        await asyncio.sleep(3)

    run = go(given=tools(hang))
    assert results(mock)[0]["content"] == agent.BROKEN and "could not check" in run.text


def test_errors_hide_the_cause_from_claude_but_not_from_the_log(mock, caplog):
    async def broken(wanted):
        raise RuntimeError("db password leaked here")

    go(given=tools(broken))
    told = results(mock)[0]
    assert told["is_error"] is True and told["content"] == agent.BROKEN
    assert "password" not in json.dumps(mock.seen) and "password" in caplog.text


def test_errors_one_failure_does_not_hide_the_other_result(mock):
    async def half(wanted):
        if wanted.order_id == "ord_0001":
            raise ToolError("This customer has no order ord_0001. Ask the customer to check the number.")
        return await get_order(wanted)

    run = go("Compare ord_0001 and ord_0002", tools(half))
    assert [r["is_error"] for r in results(mock)] == [True, False]
    assert "cannot find an order ord_0001" in run.text and "ord_0002 is open" in run.text


def test_errors_a_helpful_text_lets_claude_recover(mock):
    mock.next = ["wrong_tool"]
    run = go("What is the state of my last order?")
    assert [c.name for c in run.calls] == ["get_order", "list_orders"]
    assert "no order ord_0000" in run.calls[0].error


# Supplied: the rules of the API that the mock copies
def call_mock(mock, messages, **more):
    async def main():
        async with AsyncAnthropic(max_retries=0) as client:
            return await client.messages.create(model="claude-sonnet-5-6", max_tokens=1000, messages=messages,
                                                **{"tools": [t.definition() for t in tools()]} | more)
    return asyncio.run(main())


@pytest.mark.parametrize("change", ["text first", "missing", "two messages", "edited"])
def test_supplied_mock_refuses_a_wrong_history(mock, change):
    ask = {"role": "user", "content": "Compare ord_0001 and ord_0002"}
    content = call_mock(mock, [ask]).model_dump(mode="json", exclude_none=True)["content"]
    given = [{"type": "tool_result", "tool_use_id": b["id"], "content": "{}"} for b in content if b["type"] == "tool_use"]
    history = [ask, {"role": "assistant", "content": content}, {"role": "user", "content": given}]
    match change:
        case "text first":
            given.insert(0, {"type": "text", "text": "Here you are"})
        case "missing":
            given.pop()
        case "two messages":
            history[2:] = [{"role": "user", "content": [result]} for result in given]
        case "edited":
            history = [ask, history[1], {"role": "user", "content": given}, {"role": "assistant", "content": content}, ask]
    with pytest.raises(anthropic.BadRequestError):
        call_mock(mock, history)


def test_supplied_mock_refuses_a_forced_tool(mock):
    with pytest.raises(anthropic.BadRequestError, match="not supported for this model"):
        call_mock(mock, [{"role": "user", "content": "x"}], tool_choice={"type": "any"})
