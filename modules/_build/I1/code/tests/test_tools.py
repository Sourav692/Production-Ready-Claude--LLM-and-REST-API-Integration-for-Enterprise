"""Step 2: the tools alone, against the mock Orders API. No Claude."""
import asyncio
import json

import httpx
import pytest
from pydantic import ValidationError

import order_tools
from agent import ToolError
from crm_client import CRMClient
from token_client import orders_http


def use(orders, name, customer="cust_001", **given):
    async def main():
        async with orders_http(orders[1]) as http:
            tool = next(t for t in order_tools.order_tools(CRMClient(http), customer) if t.name == name)
            return await tool.run(tool.input(**given))
    return asyncio.run(main())


def definitions():
    return {tool.name: tool.definition() for tool in order_tools.order_tools(None, "cust_001")}


def test_get_order_returns_only_what_an_answer_needs(orders):
    assert use(orders, "get_order", order_id="ord_0001") == {
        "order_id": "ord_0001", "status": "shipped", "amount_inr": 510, "refunded_inr": 0,
        "ordered_on": use(orders, "list_orders", status="any")["orders"][-1]["ordered_on"]}


def test_get_order_of_somebody_else_looks_like_a_missing_one(orders):
    texts = []
    for order_id in ("ord_0002", "ord_9999"):
        with pytest.raises(ToolError) as e:
            use(orders, "get_order", order_id=order_id)
        texts.append(str(e.value).replace(order_id, "ID"))
    assert texts[0] == texts[1]
    assert "list_orders" in texts[0]  # what to try next


def test_get_order_an_outage_is_not_a_missing_order(orders, monkeypatch):
    monkeypatch.setattr(orders[0].chaos, "fail_rate", 1.0)
    monkeypatch.setattr(CRMClient, "RETRYABLE", set())
    with pytest.raises(httpx.HTTPStatusError):
        use(orders, "get_order", order_id="ord_0001")


@pytest.mark.parametrize("bad", ["", "the last one", "ord_1", "ord_00011", "../customers", "ord_0001/refunds", "ord_0001?x=1",
                                 "ord_0001\n", "ord_০০০১"])
def test_get_order_id_is_checked_before_it_becomes_a_url(bad):
    with pytest.raises(ValidationError):
        order_tools.GetOrder(order_id=bad)


def test_list_orders_shows_own_orders_newest_first(orders):
    found = use(orders, "list_orders", status="any")
    ids = [order["order_id"] for order in found["orders"]]
    assert ids == [f"ord_{n:04}" for n in range(241, 0, -20)] and found["more_exist"] is False
    assert set(found["orders"][0]) == {"order_id", "status", "amount_inr", "refunded_inr", "ordered_on"}


def test_list_orders_filters_by_status(orders):
    assert len(use(orders, "list_orders", status="shipped")["orders"]) == 13
    assert use(orders, "list_orders", status="open")["orders"] == []


@pytest.mark.parametrize("most, more", [(5, True), (12, True), (13, False)])
def test_list_orders_says_if_there_are_more(orders, monkeypatch, most, more):
    monkeypatch.setattr(order_tools, "MOST", most)
    found = use(orders, "list_orders", status="any")
    assert (len(found["orders"]), found["more_exist"]) == (most, more)


def test_descriptions_say_what_when_and_when_not():
    get, many = definitions()["get_order"]["description"], definitions()["list_orders"]["description"]
    for text, other in ((get, "list_orders"), (many, "get_order")):
        assert text.count(".") >= 3 and len(text) > 150 and other in text


def test_supplied_claude_never_sees_the_customer_id():
    assert "customer_id" not in json.dumps([d["input_schema"] for d in definitions().values()])


def test_supplied_definitions_are_strict():
    for definition in definitions().values():
        assert definition["strict"] is True and definition["input_schema"]["additionalProperties"] is False
