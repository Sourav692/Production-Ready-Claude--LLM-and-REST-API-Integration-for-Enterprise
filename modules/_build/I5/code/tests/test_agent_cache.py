"""Step 4: a run of the agent pays for each part of its prompt once."""
import math

import pytest

from crm_client import CRMClient
from first_call import price
from order_tools import ask
from token_client import orders_http

TWO = "Which was more expensive, ord_0001 or ord_0021?"


@pytest.fixture
def run(claude, orders, mock):
    def go(question=TWO, customer="cust_001", **options):
        async def work(client):
            async with orders_http(orders[1]) as http:
                return await ask(client, CRMClient(http), customer, question, **options)
        return claude(work)
    return go


def test_agent_reads_its_first_turn_from_the_cache(run, mock, caplog):
    caplog.set_level("INFO", logger="claude")
    result = run()
    assert result.text and result.turns == 2
    first, second = [dict(part.split("=", 1) for part in line.split()[1:]) for line in caplog.messages
                     if line.startswith("claude request_id")]
    assert int(second["cached"]) == int(first["written"]) == int(first["in"]) > 512
    assert int(second["written"]) == int(second["in"]) - int(second["cached"]) > 0


def test_agent_knows_what_it_has_spent(run, caplog):
    caplog.set_level("INFO", logger="claude")
    dollars = run().dollars
    assert math.isfinite(dollars)
    lines = [dict(part.split("=", 1) for part in line.split()[1:]) for line in caplog.messages
             if line.startswith("claude request_id")]
    assert dollars == pytest.approx(sum(float(line["cost"].removeprefix("$")) for line in lines), abs=2e-6)
    assert dollars < sum(price("claude-sonnet-5-6", int(line["in"]), int(line["out"])) for line in lines)


def test_agent_shares_tools_and_rules_between_customers(run, mock, caplog):
    run()
    caplog.set_level("INFO", logger="claude")
    run("Where is my last order?", customer="cust_002")
    first = next(line for line in caplog.messages if line.startswith("claude request_id"))
    assert int(first.split("cached=")[1].split()[0]) > 512
    assert "cust_00" not in str([(body["system"], body["tools"]) for body in mock.seen])


def test_agent_still_passes_its_options(run, mock):
    run(tool_choice={"type": "auto", "disable_parallel_tool_use": True}, effort="low")
    assert all(body["tool_choice"]["disable_parallel_tool_use"] and body["output_config"]["effort"] == "low"
               and body["cache_control"] for body in mock.seen)
