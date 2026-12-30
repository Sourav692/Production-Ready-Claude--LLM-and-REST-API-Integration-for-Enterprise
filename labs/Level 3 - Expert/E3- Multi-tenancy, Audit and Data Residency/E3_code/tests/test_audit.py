"""Step 4: the history of a refund from the audit log alone, and nobody can change it unseen."""
import json
import sqlite3

import pytest

import approvals
import audit
import jobs

LARGE = "Please refund INR 1,500 for ord_0141. Write to asha@example.com"


def accept(db, text, ticket="ticket_1"):
    jobs.accept_once(db, f"evt_{ticket}", "ticket", {"ticket_id": ticket, "customer_id": "cust_001", "text": text})


def told(db, name="ticket_1"):
    return [(row["actor"], row["event"]) for row in audit.story(db, name)]


@pytest.fixture
def entries(jobs_db):
    for n in range(3):
        with jobs_db:
            jobs_db.execute("CREATE TABLE IF NOT EXISTS x (n)")
            jobs_db.execute("INSERT INTO x VALUES (1)")
            audit.write(jobs_db, f"ticket_{n}", "system", "test", n=n)
    return jobs_db


def test_audit_a_large_refund_from_the_ticket_to_the_money(work, jobs_db):
    accept(jobs_db, LARGE)
    assert work() == ["done"]
    row = jobs_db.execute("SELECT * FROM refunds").fetchone()
    approvals.decide(jobs_db, row["id"], "approved", "meera")
    assert work() == ["done"]
    assert told(jobs_db) == told(jobs_db, row["id"]) == [
        ("customer:cust_001", "ticket.accepted"), ("agent", "refund.proposed"), ("rules", "refund.pending"),
        ("person:meera", "refund.approved"), ("system", "refund.paid")]


def test_audit_a_small_refund_is_approved_by_the_rules(work, jobs_db):
    accept(jobs_db, "Please refund INR 100 for ord_0001.")
    work()
    assert told(jobs_db)[2:] == [("rules", "refund.approved"), ("system", "refund.paid")]


def test_audit_a_declined_refund(jobs_db):
    row = approvals.propose(jobs_db, "key", "ticket_1", "cust_001", "ord_0001", 5000)
    approvals.decide(jobs_db, row["id"], "declined", "meera")
    approvals.decide(jobs_db, row["id"], "approved", "ravi")  # too late, so nothing has happened
    assert told(jobs_db)[2:] == [("person:meera", "refund.declined")]


def test_audit_names_the_model_and_the_version_of_the_prompt(work, jobs_db, spans):
    accept(jobs_db, LARGE.replace("0141", "0161"))
    work()
    facts = json.loads(audit.story(jobs_db, "ticket_1")[1]["facts"])
    name, version = facts["prompt"].split("@")
    assert facts["model"] == "claude-sonnet-5-6" and name == "refunds" and len(version) == 12
    assert (facts["order"], facts["amount_inr"]) == ("ord_0161", 1500)
    assert version in {span.attributes.get("gen_ai.prompt.version") for span in spans()}  # so it leads to the trace


def test_audit_holds_no_words_of_a_customer(work, jobs_db):
    accept(jobs_db, LARGE)
    work()
    everything = " ".join(str(tuple(row)) for row in jobs_db.execute("SELECT * FROM audit"))
    assert "asha" not in everything and "Please" not in everything


def test_audit_an_event_that_comes_twice_is_one_entry(jobs_db):
    accept(jobs_db, "x")
    accept(jobs_db, "x")
    assert len(told(jobs_db)) == 1


def test_audit_the_same_proposal_twice_is_written_once(jobs_db):
    for _ in range(2):
        approvals.propose(jobs_db, "key", "ticket_1", "cust_001", "ord_0001", 100)
    assert told(jobs_db) == [("agent", "refund.proposed"), ("rules", "refund.approved")]


def test_audit_no_entry_without_the_change(jobs_db, monkeypatch):
    row = approvals.propose(jobs_db, "key", "ticket_1", "cust_001", "ord_0001", 5000)
    before = told(jobs_db)
    monkeypatch.setattr(jobs, "INSERT", "INSERT INTO nowhere VALUES (?, ?, ?, ?, ?, ?)")
    with pytest.raises(sqlite3.OperationalError):
        approvals.decide(jobs_db, row["id"], "approved", "meera")
    assert told(jobs_db) == before and approvals.find(jobs_db, "key")["status"] == "pending"


def test_audit_outside_a_transaction_is_a_bug(jobs_db):
    with pytest.raises(RuntimeError):
        audit.write(jobs_db, "ticket_1", "system", "test")


@pytest.mark.parametrize("change", ["UPDATE audit SET actor = 'nobody'", "DELETE FROM audit", "DELETE FROM audit WHERE id = 2"])
def test_audit_refuses_changes(entries, change):
    with pytest.raises(sqlite3.IntegrityError, match="append-only"), entries:
        entries.execute(change)
    assert audit.check(entries)[::2] == (3, None)


@pytest.mark.parametrize("change, broken", [
    ("UPDATE audit SET actor = 'nobody' WHERE id = 2", 2), ("UPDATE audit SET facts = '{}' WHERE id = 1", 1),
    ("DELETE FROM audit WHERE id = 1", 2), ("DELETE FROM audit WHERE id = 2", 3), ("UPDATE audit SET at = '2020' WHERE id = 3", 3)])
def test_audit_check_finds_what_somebody_did_without_the_triggers(entries, change, broken):
    entries.execute("DROP TRIGGER audit_no_update")
    entries.execute("DROP TRIGGER audit_no_delete")
    with entries:
        entries.execute(change)
    assert audit.check(entries)[2] == broken


def test_audit_a_missing_end_shows_only_in_the_last_hash(entries):
    """check() alone cannot see it. That is why a copy of the last hash belongs somewhere else."""
    before = audit.check(entries)
    entries.execute("DROP TRIGGER audit_no_delete")
    with entries:
        entries.execute("DELETE FROM audit WHERE id = 3")
    after = audit.check(entries)
    assert after[2] is None and (after[0], after[1]) != (before[0], before[1])


def test_audit_the_log_of_one_shop_does_not_fit_into_another(entries):
    entries.tenant = "second_shop"
    assert audit.check(entries)[2] == 1


def test_audit_eight_writers_at_once_make_one_chain(jobs_db):
    from concurrent.futures import ThreadPoolExecutor

    def one(n):
        with jobs.connect() as db:
            approvals.propose(db, f"key-{n}", f"ticket_{n}", "cust_001", "ord_0001", 300)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, range(24)))
    assert audit.check(jobs_db)[::2] == (48, None)
