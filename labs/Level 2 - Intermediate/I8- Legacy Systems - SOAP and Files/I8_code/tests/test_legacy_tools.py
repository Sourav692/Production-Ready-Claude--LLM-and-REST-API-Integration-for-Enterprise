"""Step 6: two tools. One says no in clear words, the other says how old its data is."""
import json

import pytest
from fake_claude import FakeClaude, says, wants

ROWS = "ord_0001,cust_001,Asha Rao,510,received\nord_0002,cust_002,Sean,520,received\n"


@pytest.fixture
def call(claude, company, db, bank):
    """Claude wants one tool. Gives the result block and the run."""
    import payments
    from legacy_tools import ask_legacy
    from warehouse import connect

    def run(name, given, customer="cust_001", day="2026-12-28"):
        if day:
            payments.import_file(db, bank(ROWS, day=day))
        fake = FakeClaude(wants((name, given)), says("Done."))

        async def go(_):
            async with connect() as warehouse:
                return await ask_legacy(fake, warehouse.stock, db, customer, "?")
        claude(go)
        [block] = fake.requests[1]["messages"][-1]["content"]
        return block, fake
    return run


def test_stock(call):
    block, fake = call("get_stock", {"sku": "SKU-1"})
    assert json.loads(block["content"]) == {"sku": "SKU-1", "in_stock": 7, "live": True}
    assert "cust_001" not in str(fake.requests)


def test_an_unknown_product_is_a_clear_answer(call, company):
    company.requests.clear()
    block, _ = call("get_stock", {"sku": "SKU-9"})
    assert block["is_error"] and "There is no product SKU-9" in block["content"]
    assert company.requests == ["POST /soap/warehouse"]


def test_another_refusal_is_not_unknown_product(call, monkeypatch):
    import warehouse

    async def refuse(self, sku):
        raise warehouse.SoapFault("Client")
    monkeypatch.setattr(warehouse.Warehouse, "stock", refuse)
    block, _ = call("get_stock", {"sku": "SKU-1"})
    assert block["is_error"] and "problem on our side" in block["content"]


def test_a_busy_warehouse_is_not_sold_out(call, company):
    company.soap_busy = 9
    block, _ = call("get_stock", {"sku": "SKU-1"})
    assert block["is_error"] and "problem on our side" in block["content"]


def test_a_payment_with_its_date(call):
    block, _ = call("get_payment", {"order_id": "ord_0001"})
    assert json.loads(block["content"]) == {"order_id": "ord_0001", "found": True, "status": "received", "amount_inr": 510,
                                            "as_of": "2026-12-28", "days_old": 1, "outdated": False}


@pytest.mark.parametrize("day, outdated", [("2026-12-27", False), ("2026-12-26", True)])
def test_old_data_says_so(call, day, outdated):
    found = json.loads(call("get_payment", {"order_id": "ord_0001"}, day=day)[0]["content"])
    assert found["as_of"] == day and found["outdated"] is outdated


def test_payments_of_others_look_like_no_payment(call):
    others = json.loads(call("get_payment", {"order_id": "ord_0002"})[0]["content"])
    nobody = json.loads(call("get_payment", {"order_id": "ord_0777"})[0]["content"])
    assert others["found"] is False and others | {"order_id": ""} == nobody | {"order_id": ""}


def test_no_file_yet_is_not_no_payment(call):
    block, _ = call("get_payment", {"order_id": "ord_0001"}, day=None)
    assert block["is_error"] and "problem on our side" in block["content"]
