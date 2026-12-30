"""Step 4: which files and which rows do we believe?"""
from datetime import date

import pytest

HEAD = "order_id,customer_id,payer,amount_inr,status\n"
GOOD = "ord_{0:04},cust_001,Asha Rao,{0},received\n"


def many(n: int, start: int = 100) -> str:
    return "".join(GOOD.format(k) for k in range(start, start + n))


def refused(db, path) -> str:
    import payments
    with pytest.raises(payments.BadFile) as e:
        payments.import_file(db, path)
    assert [db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("payments", "files", "rejects")] == [0, 0, 0]
    return str(e.value)


def test_rows_with_line_numbers(bank):
    import payments
    data, day, promised = payments.open_file(bank(many(2)))
    assert (day, promised) == (date(2026, 12, 28), 2)
    assert [(line, row["amount_inr"]) for line, row in payments.read_rows(data, promised)] == [(2, "100"), (3, "101")]


def test_names_from_everywhere_and_commas_in_quotes(bank):
    import payments
    rows = 'ord_0001,cust_001,অনন্যা সেন,1,received\nord_0002,cust_002,"O\'Brien, ""Sean""\nJr.",2,pending\nord_0003,cust_003,A\u2028B,3,returned\n'
    found = payments.read_rows((HEAD + rows).encode("utf-8-sig"), 3)
    assert [row["payer"] for _, row in found] == ["অনন্যা সেন", 'O\'Brien, "Sean"\nJr.', "A\u2028B"]


@pytest.mark.parametrize("change, words", [
    (dict(promised=5), "3 rows, but the marker promises 5"), (dict(promised=2), "3 rows"), (dict(promised="ok"), "marker"), (dict(promised=""), "marker"),
    (dict(name="payments_2026-13-01.csv"), "date"), (dict(name="customers.csv"), "date"), (dict(day="2026-12-30"), "future"),
    (dict(encoding="utf-16"), "UTF-8"), (dict(head="order_id;customer_id;payer;amount_inr;status\n"), "columns"),
    (dict(head="order_id,customer_id,payer,status,amount_inr\n"), "columns")])
def test_a_file_that_we_cannot_trust_is_not_loaded(bank, db, change, words):
    assert words in refused(db, bank(many(3), **change))


def test_old_encoding_empty_file_and_broken_quotes(bank, db):
    assert "UTF-8" in refused(db, bank("ord_0001,cust_001,José,1,received\n", encoding="latin-1"))
    assert "columns" in refused(db, bank(b"", promised=0))
    assert "CSV" in refused(db, bank('ord_0001,cust_001,"Asha,1,received\n'))


def test_a_huge_file_is_not_read(bank, db, monkeypatch):
    import payments
    monkeypatch.setattr(payments, "MAX_BYTES", 10)
    assert "too large" in refused(db, bank(many(3)))


@pytest.mark.parametrize("row, reason", [
    ("ord_0001,cust_001,Asha,,received\n", "amount_inr"), ("ord_0001,cust_001,Asha,1_000,received\n", "amount_inr"),
    ("ord_0001,cust_001,Asha,-5,received\n", "amount_inr"), ("ord_0001,cust_001,Asha,৫,received\n", "amount_inr"),
    ('ord_0001,cust_001,Asha,"1,000",received\n', "amount_inr"), ("ord_1,cust_001,Asha,5,received\n", "order_id"),
    ("ord_0001,,Asha,5,received\n", "customer_id"), ("ord_0001,cust_001,Asha,5,maybe\n", "status"),
    ("ord_0001,cust_001,Asha,5\n", "wrong number of fields"), ("ord_0001,cust_001,Rao, Asha,5,received\n", "wrong number of fields")])
def test_a_bad_row_is_set_aside_with_line_and_reason(bank, row, reason):
    import payments
    data, _, promised = payments.open_file(bank(many(4) + row))
    good, bad = payments.sort_rows(payments.read_rows(data, promised))
    assert len(good) == 4 and [(line, why) for line, why, _ in bad] == [(6, reason)]


def test_the_same_row_twice_counts_once_and_a_contradiction_not_at_all():
    import payments
    row = dict(order_id="ord_0001", customer_id="cust_001", payer="Asha", amount_inr="5", status="received")
    others = [(n, {**row, "order_id": f"ord_{n:04}"}) for n in range(10, 20)]
    good, bad = payments.sort_rows([(2, row), (3, dict(row)), *others])
    assert len(good) == 11 and bad == []
    good, bad = payments.sort_rows([(2, row), (3, {**row, "status": "returned"}), *others])
    assert len(good) == 10 and [(line, why) for line, why, _ in bad] == [(n, "contradicts another row") for n in (2, 3)]


def test_too_many_bad_rows_mean_a_bad_file(bank, db):
    assert "2 of 5 rows are bad, most often: status" == refused(db, bank(many(3) + many(2, 200).replace("received", "RECEIVED")))
