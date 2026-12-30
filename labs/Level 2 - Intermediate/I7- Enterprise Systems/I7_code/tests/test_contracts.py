"""Step 3: a contract finds what would break us, names the place, and shows no data."""
import asyncio
from copy import deepcopy

import httpx
import pytest

from contracts import JIRA_PAGE, ORDER, ORDERS_PAGE, SALESFORCE_PAGE, SAP_PAGE, SERVICENOW_PAGE, problems
from test_contract import ask_enterprise, ask_orders

GOOD = {"id": "ord_0001", "customer_id": "cust_001", "status": "shipped", "amount": 510, "refunded": 0,
        "created_at": "2026-11-20T00:00:00Z"}
CASES = {"done": True, "records": [{"Id": "500A", "Subject": "Asha Rao was charged twice", "Status": "New",
                                  "IsClosed": False, "ContactEmail": "asha@example.com"}]}


def changed(answer: dict, **new) -> dict:
    return {**deepcopy(answer), **new}


def without(answer: dict, name: str) -> dict:
    return {key: value for key, value in answer.items() if key != name}


def test_good_answers_have_no_problems():
    assert problems(ORDER, GOOD) == []
    assert problems(ORDERS_PAGE, {"data": [GOOD], "next_cursor": None}) == []
    assert problems(SALESFORCE_PAGE, CASES) == []


def test_more_fields_are_no_problem():
    assert problems(ORDER, changed(GOOD, currency="INR", gift=True)) == []


@pytest.mark.parametrize("name", GOOD)
def test_order_every_field_that_we_read_is_required(name):
    [found] = problems(ORDER, without(GOOD, name))
    assert found.startswith("$: ") and f"'{name}'" in found


@pytest.mark.parametrize("name, value", [("amount", "510"), ("amount", 5.5), ("refunded", None), ("status", 3),
                                         ("created_at", 1763596800), ("created_at", "20/11/2026")])
def test_order_another_type_is_found(name, value):
    [found] = problems(ORDER, changed(GOOD, **{name: value}))
    assert found.startswith(f"$.{name}: ")


def test_problems_never_show_a_value():
    page = changed(CASES, records=[{**CASES["records"][0], "Id": 7, "Subject": ["asha@example.com"]}])
    found = problems(SALESFORCE_PAGE, page)
    assert [line.partition(":")[0] for line in found] == ["$.records[0].Id", "$.records[0].Subject"]
    assert "asha" not in " ".join(found)


def test_salesforce_a_renamed_field_is_named():
    page = changed(CASES, records=[{**without(CASES["records"][0], "Status"), "status": "New"}])
    [found] = problems(SALESFORCE_PAGE, page)
    assert found == "$.records[0]: 'Status' is a required property"


def test_salesforce_a_page_with_more_needs_the_link():
    assert "nextRecordsUrl" in " ".join(problems(SALESFORCE_PAGE, changed(CASES, done=False)))
    assert problems(SALESFORCE_PAGE, changed(CASES, done=False, nextRecordsUrl="/query/abc-1")) == []


def test_salesforce_a_case_may_have_no_subject():
    assert problems(SALESFORCE_PAGE, changed(CASES, records=[{**CASES["records"][0], "Subject": None}])) == []


def test_an_empty_page_proves_nothing():
    assert problems(SALESFORCE_PAGE, changed(CASES, records=[]))
    assert problems(ORDERS_PAGE, {"data": [], "next_cursor": None})


def asked(ask, answer) -> list[str]:
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://sandbox") as http:
            return await ask(http)
    return asyncio.run(go())


def test_the_single_order_is_checked_too():
    """The list is right, and the page of one order is not."""
    def answer(request):
        lists = request.url.path == "/orders"
        return httpx.Response(200, json={"data": [GOOD], "next_cursor": None} if lists else without(GOOD, "refunded"))
    assert asked(ask_orders, answer) == ["$: 'refunded' is a required property"]


def test_an_error_page_is_no_answer():
    with pytest.raises(httpx.HTTPStatusError):
        asked(lambda http: ask_enterprise("salesforce", http), lambda request: httpx.Response(401, json=[{"errorCode": "INVALID_SESSION_ID"}]))


@pytest.mark.parametrize("contract, answer, place", [
    (SERVICENOW_PAGE, {"result": [{"number": "INC1", "short_description": "", "state": "1", "active": True, "caller_id": "a"}]},
     "$.result[0].active"),  # the real one sends the text "true"
    (JIRA_PAGE, {"issues": [{"id": "1", "key": "SUP-1"}]}, "$.issues[0]"),  # the parameter fields was forgotten
    (SAP_PAGE, {"d": {"results": [{"SalesOrder": "1", "PurchaseOrderByCustomer": "", "SoldToParty": "1"}]}}, "$.d.results[0]")])
def test_the_other_systems_have_contracts_too(contract, answer, place):
    [found] = problems(contract, answer)
    assert found.startswith(f"{place}: ")
