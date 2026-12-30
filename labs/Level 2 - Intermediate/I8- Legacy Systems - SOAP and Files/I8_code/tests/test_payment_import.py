"""Step 5: a file is loaded completely or not at all, once, and never backwards in time."""
import subprocess
import sys

import pytest


def many(n: int) -> str:
    return "".join(f"ord_{k:04},cust_001,Asha Rao,{k},received\n" for k in range(100, 100 + n))


def table(db) -> list[tuple]:
    return [tuple(row) for row in db.execute("SELECT order_id, amount_inr, status, as_of FROM payments ORDER BY order_id")]


ONE = "ord_0001,cust_001,Asha Rao,{},{}\n"


def test_no_marker_means_wait(bank, db):
    import payments
    path = bank(many(3), promised="missing")
    assert payments.import_file(db, path) == "not ready, the .done file is missing" and table(db) == []


def test_the_second_time_changes_nothing(bank, db):
    import payments
    path = bank(many(3) + "ord_0009,cust_001,অনন্যা,,received\n" + many(1))
    assert payments.import_file(db, path) == "loaded 3, repeated 1, set aside 1"
    before = list(db.iterdump())
    assert payments.import_file(db, path) == "seen before" and list(db.iterdump()) == before
    assert "অনন্যা" in db.execute("SELECT row FROM rejects WHERE line = 5 AND reason = 'amount_inr'").fetchone()[0]


def test_a_quiet_day_is_a_new_file(bank, db):
    import payments
    for day in ("2026-12-27", "2026-12-28"):
        assert payments.import_file(db, bank("", day=day)).startswith("loaded 0")
    assert str(payments.newest(db)) == "2026-12-28"


def test_a_correction_wins_and_an_old_file_does_not(bank, db):
    import payments
    payments.import_file(db, bank(ONE.format(510, "pending")))
    payments.import_file(db, bank(ONE.format(510, "received")))  # the same day, sent again
    assert table(db) == [("ord_0001", 510, "received", "2026-12-28")]
    payments.import_file(db, bank(ONE.format(510, "pending") + many(1), day="2026-12-25"))
    assert table(db)[0] == ("ord_0001", 510, "received", "2026-12-28") and len(table(db)) == 2


@pytest.mark.parametrize("victim", ["payments", "rejects"])
def test_an_error_in_the_middle_leaves_nothing(bank, db, victim):
    import sqlite3

    import payments
    db.execute(f"CREATE TRIGGER stop BEFORE INSERT ON {victim} WHEN (SELECT count(*) FROM payments) >= 2 "
               "BEGIN SELECT RAISE(ABORT, 'planned'); END")
    path = bank(many(6) + "ord_0009,cust_001,Asha,,received\n")
    with pytest.raises(sqlite3.IntegrityError):
        payments.import_file(db, path)
    assert table(db) == [] and db.execute("SELECT count(*) FROM files").fetchone()[0] == 0
    db.execute("DROP TRIGGER stop")
    assert payments.import_file(db, path) == "loaded 6, repeated 0, set aside 1"


def test_the_program_is_killed_in_the_middle():
    import crash_test
    r = subprocess.run([sys.executable, crash_test.__file__], capture_output=True, text=True, timeout=60)
    assert "died with code 9. In the database: 0 payments and 0 files" in r.stdout
    assert "In the database: 5000 payments and 1 files" in r.stdout


def test_a_bad_file_does_not_stop_the_next_one(bank, db, capsys):
    import payments
    bank(many(3), day="2026-12-26", promised=9)
    inbox = bank(many(3), day="2026-12-27").parent
    assert payments.load(db, inbox) is False and len(table(db)) == 3
    assert "Asha" not in capsys.readouterr().out
