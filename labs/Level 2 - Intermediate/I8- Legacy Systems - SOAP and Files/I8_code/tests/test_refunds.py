"""Step 4 (test_refund...) and step 5 (test_loop...): an agent that pays money.

With the mock of Claude and a real server for the Orders API."""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import time

import httpx
import pytest
from anthropic import AsyncAnthropic
from anthropic.types import ToolUseBlock
from pydantic import BaseModel

import agent
import crm_client
import refund_job
from agent import BROKEN, NOT_RUN, UNKNOWN, AgentStopped, Call, Limits, Run, Tool, ToolError
from crm_client import CRMClient
from token_client import orders_http


# --- step 5: the loop, with invented tools
class Nothing(BaseModel):
    pass


def play(*tools: Tool, names: list[str]) -> tuple[Run, list[dict]]:
    run = Run()
    blocks = [ToolUseBlock(id=f"t{i}", name=name, input={}, type="tool_use") for i, name in enumerate(names)]
    return run, asyncio.run(agent.run_all({t.name: t for t in tools}, blocks, run))


def busy(name: str, writes: bool, diary: list) -> Tool:
    async def work(_):
        diary.append(f"{name} starts")
        await asyncio.sleep(0.02)
        diary.append(f"{name} ends")
        return {}
    return Tool(name, "", Nothing, work, writes=writes)


def failing(name: str, error: Exception, writes: bool = True) -> Tool:
    async def work(_):
        raise error
    return Tool(name, "", Nothing, work, writes=writes)


def test_loop_readers_run_together():
    diary = []
    play(busy("a", False, diary), busy("b", False, diary), names=["a", "b"])
    assert diary[:2] == ["a starts", "b starts"]


def test_loop_with_a_writer_everything_runs_in_order():
    diary = []
    _, results = play(busy("a", False, diary), busy("pay", True, diary), names=["a", "pay", "a"])
    assert diary == ["a starts", "a ends", "pay starts", "pay ends", "a starts", "a ends"]
    assert [r["tool_use_id"] for r in results] == ["t0", "t1", "t2"]


def test_loop_a_writer_that_breaks_is_unknown_and_a_reader_is_not():
    run, results = play(failing("pay", httpx.ReadTimeout("x")), failing("look", httpx.ReadTimeout("x"), False),
                        names=["look", "pay"])
    assert [r["content"] for r in results] == [BROKEN, UNKNOWN] and all(r["is_error"] for r in results)
    assert [call.name for call in run.unsure] == ["pay"]


def test_loop_a_clear_no_is_not_unknown():
    run, results = play(failing("pay", ToolError("Nothing was paid.")), names=["pay", "pay"])
    assert [r["content"] for r in results] == ["Nothing was paid."] * 2 and run.unsure == []


def test_loop_after_an_unknown_outcome_nothing_more_runs():
    diary = []
    _, results = play(failing("pay", RuntimeError("x")), busy("b", True, diary), names=["pay", "b", "b"])
    assert diary == [] and [r["content"] for r in results] == [UNKNOWN, NOT_RUN, NOT_RUN]
    assert [r["tool_use_id"] for r in results] == ["t0", "t1", "t2"] and all(r["is_error"] for r in results)


def test_loop_a_slow_writer_is_unknown(monkeypatch):
    monkeypatch.setattr(agent, "TOOL_SECONDS", 0.01)
    run, results = play(busy("pay", True, []), names=["pay"])
    assert results[0]["content"] == UNKNOWN and len(run.unsure) == 1


def test_loop_an_unknown_tool_is_no_writer():
    run, results = play(busy("pay", True, []), names=["guess"])
    assert "There is no tool 'guess'" in results[0]["content"] and run.unsure == []


def test_supplied_only_writers_can_be_unsure():
    assert [c.name for c in Run(calls=[Call("look", {}), Call("pay", {}, writes=True)]).unsure] == ["pay"]


# --- step 4: refunds
@pytest.fixture(scope="module")
def shop(orders):
    """A second login that may refund. Gives the state of the Orders API and its address."""
    import orders_auth
    state, url = orders
    secret = orders_auth.add_client(state.db_path, "resolvedesk-refunds", ["orders:read", "refunds:write"])
    before = {name: os.environ.get(name) for name in ("ORDERS_CLIENT_ID", "ORDERS_CLIENT_SECRET")}
    os.environ |= {"ORDERS_CLIENT_ID": "resolvedesk-refunds", "ORDERS_CLIENT_SECRET": secret}
    yield state, url
    os.environ |= {name: value for name, value in before.items() if value}


@pytest.fixture
def chaos(shop, monkeypatch):
    monkeypatch.setattr(shop[0].chaos, "lose_refunds", True)
    monkeypatch.setattr(shop[0].chaos, "answers", 0)
    monkeypatch.setattr(shop[0].chaos, "slow_seconds", 1)
    return shop[0].chaos


def paid(shop, order: str) -> list[int]:
    with sqlite3.connect(shop[0].db_path) as db:
        return [amount for (amount,) in db.execute("SELECT amount FROM refunds WHERE order_id = ?", (order,))]


@pytest.fixture
def ticket(shop, mock, monkeypatch):
    """Work on one ticket, like the program would. patience: how long to wait for an answer."""
    monkeypatch.setattr(crm_client.random, "uniform", lambda low, high: 0)

    def work(text, ticket="ticket_1", customer="cust_001", planned=(), attempts=4, patience=0.3, **options) -> Run:
        from refund_tools import resolve
        mock.next = list(planned)

        async def go():
            async with AsyncAnthropic(max_retries=0) as client, orders_http(shop[1]) as http:
                http.timeout = patience
                return await resolve(client, CRMClient(http, attempts), customer, ticket, text, **options)
        return asyncio.run(go())
    return work


def last_result(run: Run) -> str | None:
    return run.calls[-1].error


def test_refund_is_paid_after_a_look_at_the_order(ticket, shop):
    run = ticket("Please refund INR 100 for ord_0001.")
    assert [call.name for call in run.calls] == ["get_order", "refund_order"] and run.unsure == []
    assert run.text == "INR 100 for order ord_0001 has been refunded." and paid(shop, "ord_0001") == [100]


def test_refund_the_same_ticket_again_is_one_refund(ticket, shop):
    first, second = ticket("Please refund INR 100 for ord_0021."), ticket("Please refund INR 100 for ord_0021.")
    assert first.text == second.text and paid(shop, "ord_0021") == [100]


def test_refund_works_again_when_nothing_is_left(ticket, shop):
    text = "Please refund ord_0041."  # the whole amount
    assert ticket(text).text == ticket(text).text and paid(shop, "ord_0041") == [910]


def test_refund_another_ticket_is_another_refund(ticket, shop):
    for name in ("ticket_1", "ticket_2"):
        ticket("Please refund INR 100 for ord_0061.", name)
    assert paid(shop, "ord_0061") == [100, 100]


def test_refund_two_orders_in_one_ticket(ticket, shop):
    run = ticket("Please refund INR 100 each for ord_0081 and ord_0101.")
    assert run.unsure == [] and paid(shop, "ord_0081") == paid(shop, "ord_0101") == [100]


def test_refund_asked_twice_in_one_turn_is_one_refund(ticket, shop):
    ticket("Please refund INR 100 for ord_0121.", planned=["", "refund_twice"])
    assert paid(shop, "ord_0121") == [100]


def test_refund_another_amount_in_a_second_run_is_refused(ticket, shop):
    ticket("Please refund INR 100 for ord_0141.")
    run = ticket("Please refund INR 100 for ord_0141.", planned=["", "other_amount"])
    assert "another amount" in last_result(run) and run.unsure == [] and paid(shop, "ord_0141") == [100]


@pytest.mark.parametrize("text, order, reason", [
    ("Please refund INR 1,001 for ord_0161.", "ord_0161", "needs a colleague"),
    ("Please refund INR 900 for ord_0002.", "ord_0002", "This customer has no order"),
    ("Please refund INR 900 for ord_0011.", "ord_0011", "less than this amount is left")])
def test_refund_refused(ticket, shop, text, order, reason):
    customer = "cust_011" if order == "ord_0011" else "cust_001"  # ord_0011 costs 610 and is cancelled
    run = ticket(text, customer=customer)
    assert reason in last_result(run) and run.unsure == [] and paid(shop, order) == []


def test_refund_checks_the_owner_itself(shop):
    """Even if Claude skips get_order."""
    from refund_tools import RefundOrder, refund_tool

    async def go():
        async with orders_http(shop[1]) as http:
            tool = refund_tool(CRMClient(http), "cust_001", "ticket_1")
            await tool.run(RefundOrder(order_id="ord_0002", amount_inr=100))
    with pytest.raises(ToolError, match="has no order"):
        asyncio.run(go())
    assert paid(shop, "ord_0002") == []


def test_refund_nothing_is_paid_if_the_order_cannot_be_checked(ticket, shop, monkeypatch):
    async def down(*_):
        raise httpx.ReadTimeout("planned")
    monkeypatch.setattr("refund_tools.own_order", down)
    run = ticket("Please refund INR 100 for ord_0181.")
    assert "could not check the order" in last_result(run) and run.unsure == [] and paid(shop, "ord_0181") == []


def refuse_with(monkeypatch, status: int) -> None:
    async def refund(*_):
        request = httpx.Request("POST", "http://orders")
        raise httpx.HTTPStatusError("x", request=request, response=httpx.Response(status, request=request))
    monkeypatch.setattr(CRMClient, "refund", refund)


def test_refund_with_a_login_that_may_not_refund(ticket, monkeypatch):
    refuse_with(monkeypatch, 403)
    run = ticket("Please refund INR 100 for ord_0181.")
    assert "Nothing was paid" in last_result(run) and run.unsure == []


@pytest.mark.parametrize("status", [429, 503])
def test_loop_a_busy_server_is_unknown_too(ticket, monkeypatch, status):
    refuse_with(monkeypatch, status)
    assert last_result(ticket("Please refund INR 100 for ord_0181.")) == UNKNOWN


def test_refund_lost_answer_is_still_one_refund(ticket, shop, chaos):
    run = ticket("Please refund INR 100 for ord_0201.")
    assert "has been refunded" in run.text and chaos.answers == 2 and paid(shop, "ord_0201") == [100]


def test_loop_without_an_answer_is_reported_as_unknown(ticket, shop, chaos):
    run = ticket("Please refund INR 100 for ord_0221.", attempts=1)
    assert last_result(run) == UNKNOWN and "could not confirm" in run.text and len(run.unsure) == 1
    chaos.lose_refunds = False
    assert "has been refunded" in ticket("Please refund INR 100 for ord_0221.").text
    assert paid(shop, "ord_0221") == [100]


def test_refund_stopped_by_the_clock_can_be_run_again(ticket, shop, chaos):
    chaos.slow_seconds = 3
    with pytest.raises(AgentStopped) as stopped:
        ticket("Please refund INR 100 for ord_0241.", limits=Limits(seconds=1), patience=10)
    assert stopped.value.reason == "max_seconds" and [c.name for c in stopped.value.run.unsure] == ["refund_order"]
    chaos.lose_refunds = False
    ticket("Please refund INR 100 for ord_0241.")
    assert paid(shop, "ord_0241") == [100]


def test_refund_survives_a_killed_process(shop, chaos, tmp_path):
    """The server has paid, the answer is on its way, and our process dies."""
    chaos.slow_seconds = 4
    command = [sys.executable, refund_job.__file__, "ticket_9", "ord_0005", "100"]
    environment = os.environ | {"ORDERS_URL": shop[1]}
    process = subprocess.Popen(command, env=environment, cwd=tmp_path)
    end = time.monotonic() + 20
    while not paid(shop, "ord_0005") and time.monotonic() < end:
        time.sleep(0.05)
    assert process.poll() is None
    process.kill()
    process.wait()
    chaos.lose_refunds = False
    again = subprocess.run(command, env=environment, cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert again.returncode == 0 and "refunded in total: INR 100" in again.stdout
    assert paid(shop, "ord_0005") == [100]


def test_supplied_claude_sees_the_tool_but_no_ticket_and_no_customer(ticket, mock):
    ticket("Where is ord_0001?")
    tool = next(t for t in mock.seen[0]["tools"] if t["name"] == "refund_order")
    assert tool["strict"] and set(tool["input_schema"]["properties"]) == {"order_id", "amount_inr"}
    assert "ticket_1" not in json.dumps(mock.seen[0]) and "cust_001" not in json.dumps(mock.seen[0])
