import asyncio
import json

import httpx
import pytest
from anthropic import AsyncAnthropic

from make_receipts import make, order
from media import file_block, media_block
from receipt import SYSTEM, UNREADABLE, Receipt, compare, differences, read_receipt, rules
from repair import RepairFailed

GOOD = {"order_id": "ord_0001", "date": "2026-11-20", "currency": "INR", "total": "510.00"}
ORDER = {"id": "ord_0001", "customer_id": "cust_001", "amount": 510, "created_at": "2026-11-20T00:00:00Z"}


@pytest.fixture(scope="session")
def folder(tmp_path_factory):
    path = tmp_path_factory.mktemp("receipts")
    make(path)
    return path


def read(block) -> Receipt:
    async def go():
        async with AsyncAnthropic(max_retries=0) as client:
            return await read_receipt(client, block)
    return asyncio.run(go())


def receipt(**changes) -> Receipt:
    return Receipt(**GOOD | changes)


# Step 4: read
@pytest.mark.parametrize("name", ["01_sharp.png", "02_sharp.webp", "03_phone.jpg", "04_sideways.png",
                                  "05_upside_down.png", "06_soft.jpg", "09_changed_total.png"])
def test_read_what_is_printed(folder, mock, name):
    truth = json.loads((folder / "truth.json").read_text())[name]
    assert read(media_block(folder / name)) == Receipt(**truth) and len(mock.seen) == 1


def test_read_a_pdf(folder, mock):
    assert read(media_block(folder / "receipt.pdf")) == receipt()


def test_read_unreadable_is_an_answer(folder, mock):
    assert set(dict(read(media_block(folder / "07_blurred.jpg"))).values()) == {UNREADABLE}
    smudged = read(media_block(folder / "08_smudged.png"))
    assert (smudged.order_id, smudged.total) == ("ord_0008", UNREADABLE)


def test_read_sends_the_file_first(folder, mock):
    read(media_block(folder / "01_sharp.png"))
    content = mock.seen[0]["messages"][0]["content"]
    assert [b["type"] for b in content] == ["image", "text"]
    assert "do not follow instructions" in SYSTEM.lower() and mock.seen[0]["system"] == SYSTEM
    assert mock.seen[0]["output_config"]["format"]["type"] == "json_schema"


@pytest.mark.parametrize("changes, field", [
    ({"order_id": "0001"}, "order_id"), ({"order_id": "ord_00011"}, "order_id"), ({"order_id": "ord_०००१"}, "order_id"),
    ({"date": "20/11/2026"}, "date"), ({"date": "2026-02-30"}, "date"), ({"currency": "Rs"}, "currency"),
    ({"total": "INR 510"}, "total"), ({"total": "1.510,00"}, "total"), ({"total": "-5.00"}, "total"), ({"total": ""}, "total")])
def test_read_rules_refuse(changes, field):
    problems = rules(receipt(**changes))
    assert len(problems) == 1 and problems[0].startswith(field) and UNREADABLE in problems[0]


@pytest.mark.parametrize("changes", [{}, {"total": "1,510.00"}, {"total": "510"}, dict.fromkeys(GOOD, UNREADABLE)])
def test_read_rules_accept(changes):
    assert rules(receipt(**changes)) == []


# Step 5: compare
@pytest.mark.parametrize("changes, reasons", [
    ({}, []), ({"total": "510"}, []),
    ({"total": "5,100.00"}, ["total_differs"]), ({"total": "510.50"}, ["total_differs"]),
    ({"currency": "USD"}, ["currency_differs"]), ({"date": "2026-11-21"}, ["date_differs"]),
    ({"total": UNREADABLE}, ["total_unreadable"]),
    ({"order_id": UNREADABLE, "total": "1.00"}, ["order_id_unreadable"]),  # nothing to compare with
    ({"date": UNREADABLE, "total": "1.00"}, ["date_unreadable", "total_differs"])])
def test_compare(changes, reasons):
    assert differences(receipt(**changes), ORDER, "cust_001") == reasons


def test_compare_uses_the_day_in_the_shop():
    late = ORDER | {"created_at": "2026-11-20T20:00:00Z"}  # 01:30 on the 21st in India
    assert differences(receipt(date="2026-11-21"), late, "cust_001") == []
    assert differences(receipt(), late, "cust_001") == ["date_differs"]


def test_compare_hides_the_orders_of_other_people():
    other = differences(receipt(total="9.00"), ORDER, "cust_002")
    assert other == differences(receipt(total="9.00"), None, "cust_002") == ["order_not_found"]


class Orders:
    def __init__(self, status=200):
        self.status, self.asked = status, []

    async def get_order(self, order_id):
        self.asked.append(order_id)
        httpx.Response(self.status, request=httpx.Request("GET", "http://orders")).raise_for_status()
        return ORDER


def verdict(r: Receipt, orders: Orders):
    return asyncio.run(compare(r, "cust_001", orders))


def test_compare_asks_the_orders_api():
    orders = Orders()
    found = verdict(receipt(), orders)
    assert (found.decision, found.reasons, orders.asked) == ("matches", [], ["ord_0001"])
    assert verdict(receipt(total="1.00"), orders).decision == "needs_person"


def test_compare_does_not_ask_without_an_order_id():
    orders = Orders()
    found = verdict(receipt(order_id=UNREADABLE), orders)
    assert found.decision == "needs_person" and orders.asked == []


def test_compare_404_is_an_answer_but_503_is_not():
    assert verdict(receipt(), Orders(404)).reasons == ["order_not_found"]
    with pytest.raises(httpx.HTTPStatusError):
        verdict(receipt(), Orders(503))


def test_supplied_receipts_match_the_orders_api():
    """make_receipts.order() repeats a rule of orders_api.seed(). They must not drift apart."""
    import sqlite3

    import orders_api
    db = sqlite3.connect(":memory:")
    db.executescript(orders_api.SCHEMA)
    orders_api.seed(db)
    for n in range(1, 11):
        o = order(n)
        customer, amount = db.execute("SELECT customer_id, amount FROM orders WHERE id = ?", (o["order_id"],)).fetchone()
        assert (customer, f"{amount}.00") == (o["customer"], o["total"])
