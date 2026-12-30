"""The only tests that leave this computer. They cost a little money, so they need a switch:

RUN_LIVE=1 python -m pytest -q -s test_live.py            every night, and before a release
RUN_LIVE=1 python -m pytest -q -s test_live.py -k claude  only Claude

With the switch, a missing setting is a failure and not a skip. Otherwise, nobody notices that nothing was tested."""
import asyncio
import os

import pytest
from anthropic import AsyncAnthropic

from agent import Limits
from enterprise import SYSTEMS, connect
from order_tools import ask
from test_contract import ENTERPRISE, ask_enterprise, ask_orders
from token_client import orders_http
from triage import Category, triage

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to call real services")


def setting(name: str) -> str:
    assert os.getenv(name), f"RUN_LIVE=1, but {name} is not set"
    return os.environ[name]


def with_claude(work):
    async def go():
        async with AsyncAnthropic(timeout=60, max_retries=0) as client:  # no retry: we want to see the first failure
            print(f"\nasking {client.base_url}")
            return await work(client)
    return asyncio.run(go())


def test_claude_understands_a_double_charge():
    """Key, model ID, network and output schema work. The words of the summary are not checked."""
    labels = with_claude(lambda client: triage(client, "I was charged twice for order ord_0042."))
    assert labels.category is Category.billing
    assert labels.order_id == "ord_0042"


def test_claude_accepts_our_tools():
    """The API takes our tool schemas, and our history with thinking blocks and a tool result."""
    class Orders:
        async def get_order(self, order_id: str) -> dict:
            return {"id": order_id, "customer_id": "cust_002", "status": "shipped", "amount": 920, "refunded": 0,
                    "created_at": "2026-11-24T00:00:00Z"}

    run = with_claude(lambda client: ask(client, Orders(), "cust_002", "What is the status of ord_0042?",
                                         limits=Limits(turns=3, dollars=0.02)))
    assert ("get_order", {"order_id": "ord_0042"}) in [(call.name, call.input) for call in run.calls]
    assert run.text


def test_orders_contract_on_the_sandbox():
    async def go():
        setting("ORDERS_CLIENT_ID"), setting("ORDERS_CLIENT_SECRET")
        async with orders_http(setting("ORDERS_SANDBOX_URL")) as http:
            return await ask_orders(http)
    assert asyncio.run(go()) == []


@pytest.mark.parametrize("name", ENTERPRISE)
def test_enterprise_contracts_on_the_sandbox(name):
    """Needs the settings of all systems, such as SNOW_URL, SNOW_USER and SNOW_SECRET. Choose one with -k servicenow."""
    assert not os.getenv("ENTERPRISE_URL"), "ENTERPRISE_URL is set, and this test would only ask the mock"

    async def go():
        for part in ("URL", "USER", "SECRET"):
            setting(f"{SYSTEMS[name].env}_{part}")
        async with connect([name]) as vendors:
            return await ask_enterprise(name, vendors[name].http)
    assert asyncio.run(go()) == []
