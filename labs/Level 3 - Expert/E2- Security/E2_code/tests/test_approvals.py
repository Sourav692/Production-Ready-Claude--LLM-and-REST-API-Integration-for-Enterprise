"""Steps 2 and 3: the rules pay a little, a person decides about the rest, and the row is what gets paid."""
import asyncio
import json
import sqlite3
import threading

import httpx
import pytest

import approvals
import jobs
from agent import ToolError
from crm_client import CRMClient
from token_client import orders_http

NOW = 1_800_000_000.0


def ask_for(db, amount, key="k1", customer="cust_001", now=NOW, order="ord_0001"):
    return approvals.propose(db, key.ljust(12, "0"), "ticket_1", customer, order, amount, now)


@pytest.fixture
def bank(refunds):
    """bank("ord_0001") gives what was paid for this order."""
    def paid(order):
        with sqlite3.connect(refunds[0].db_path) as db:
            return [amount for (amount,) in db.execute("SELECT amount FROM refunds WHERE order_id = ?", (order,))]
    return paid


@pytest.fixture
def refund(refunds, jobs_db):
    """Call the tool as a fooled model would: refund(order, amount, ticket)."""
    def run(order, amount, ticket="ticket_1", customer="cust_001"):
        from refund_tools import RefundOrder, refund_tool

        async def go():
            async with orders_http(refunds[1]) as http:
                tool = refund_tool(CRMClient(http, 1), customer, ticket, jobs_db)
                return await tool.run(RefundOrder(order_id=order, amount_inr=amount))
        return asyncio.run(go())
    return run


# --- step 2: the rules
@pytest.mark.parametrize("amount, status, who", [(1, "approved", "rules"), (1000, "approved", "rules"), (1001, "pending", None)])
def test_rules_the_limit_for_one_refund(jobs_db, amount, status, who):
    row = ask_for(jobs_db, amount)
    assert (row["status"], row["decided_by"], row["amount_inr"]) == (status, who, amount)


def test_rules_the_limit_for_one_day(jobs_db):
    found = [ask_for(jobs_db, amount, f"k{i}")["status"] for i, amount in enumerate([1000, 900, 101, 100, 1])]
    assert found == ["approved", "approved", "pending", "approved", "pending"]


def test_rules_the_day_ends_and_customers_do_not_share_it(jobs_db):
    for i in range(2):
        ask_for(jobs_db, 1000, f"k{i}")
    assert ask_for(jobs_db, 1000, "other", customer="cust_002")["status"] == "approved"
    assert ask_for(jobs_db, 1000, "soon", now=NOW + 86_399)["status"] == "pending"
    assert ask_for(jobs_db, 1000, "later", now=NOW + 86_401)["status"] == "approved"


def test_rules_only_money_that_the_rules_gave_counts(jobs_db):
    big = ask_for(jobs_db, 5000, "big")
    approvals.decide(jobs_db, big["id"], "approved", "ravi")
    failed = ask_for(jobs_db, 1000, "bad")
    with jobs_db:
        jobs_db.execute("UPDATE refunds SET status = 'failed' WHERE id = ?", (failed["id"],))
    assert [ask_for(jobs_db, 1000, key)["status"] for key in ("a", "b", "c")] == ["approved", "approved", "pending"]


def test_rules_the_same_key_is_the_same_row(jobs_db):
    first, again = ask_for(jobs_db, 700), ask_for(jobs_db, 900)
    assert first["id"] == again["id"] and again["amount_inr"] == 700


def test_rules_tickets_at_the_same_moment_share_the_limit(jobs_db, tmp_path):
    ready, found = threading.Barrier(8), []

    def one(i):
        with jobs.connect(str(tmp_path / "jobs.db")) as db:
            ready.wait()
            found.append(ask_for(db, 1000, f"k{i}")["status"])
    threads = [threading.Thread(target=one, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(found) == ["approved"] * 2 + ["pending"] * 6


def test_tool_pays_a_small_refund_once(refund, bank):
    first, again = refund("ord_0001", 100), refund("ord_0001", 100)
    assert first == again == {"status": "paid", "order_id": "ord_0001", "asked_inr": 100, "refunded_inr": 100}
    assert bank("ord_0001") == [100]


def test_tool_a_big_refund_waits_and_nothing_is_paid(refund, bank, jobs_db):
    assert refund("ord_0121", 1700) == {"status": "waiting_for_person", "order_id": "ord_0121", "asked_inr": 1700, "refunded_inr": 0}
    assert bank("ord_0121") == [] and jobs.claim(jobs_db, 60) is None


def test_tool_many_small_refunds_reach_the_day_limit(refund, bank):
    orders = ["ord_0141", "ord_0161", "ord_0181", "ord_0201"]
    found = [refund(order, 1000)["status"] for order in orders]
    assert found == ["paid", "paid", "waiting_for_person", "waiting_for_person"]
    assert [bank(order) for order in orders] == [[1000], [1000], [], []]


def test_tool_more_than_is_left_takes_no_time_of_a_person(refund, jobs_db):
    with pytest.raises(ToolError, match="less than this amount is left"):
        refund("ord_0021", 50_000)
    assert jobs_db.execute("SELECT count(*) FROM refunds").fetchone()[0] == 0


def test_tool_a_cancelled_order_and_an_order_with_too_little_left(refund, jobs_db):
    with pytest.raises(ToolError, match="cancelled"):
        refund("ord_0003", 5, customer="cust_003")
    refund("ord_0041", 900)  # it cost 910
    with pytest.raises(ToolError, match="less than this amount is left"):
        refund("ord_0041", 11, "ticket_2")
    assert jobs_db.execute("SELECT count(*) FROM refunds").fetchone()[0] == 1


def test_tool_another_customer_gets_no_row(refund, jobs_db, bank):
    with pytest.raises(ToolError, match="has no order"):
        refund("ord_0002", 5)
    assert jobs_db.execute("SELECT count(*) FROM refunds").fetchone()[0] == 0 and bank("ord_0002") == []


def test_tool_another_amount_for_the_same_ticket(refund, bank):
    refund("ord_0221", 100)
    with pytest.raises(ToolError, match="another amount"):
        refund("ord_0221", 200)
    assert bank("ord_0221") == [100]


# --- step 3: a person
def test_person_approves_and_the_worker_pays_the_row(refund, bank, work, jobs_db):
    refund("ord_0241", 2500, "ticket_31")
    [row] = jobs_db.execute("SELECT * FROM refunds").fetchall()
    assert approvals.decide(jobs_db, row["id"], "approved", "ravi")["decided_by"] == "person:ravi"
    assert work() == ["done"] and bank("ord_0241") == [2500]
    row = approvals.find(jobs_db, row["id"])
    assert row["status"] == "paid" and row["refund_id"].startswith("ref_")
    assert refund("ord_0241", 2500, "ticket_31")["status"] == "paid" and bank("ord_0241") == [2500]


def test_person_declines(refund, bank, work, jobs_db):
    refund("ord_0101", 1500, "ticket_32")
    [row] = jobs_db.execute("SELECT * FROM refunds").fetchall()
    approvals.decide(jobs_db, row["id"], "declined", "ravi")
    assert work() == [] and bank("ord_0101") == []
    assert refund("ord_0101", 1500, "ticket_32")["status"] == "declined"


@pytest.mark.parametrize("second", ["approved", "declined"])
def test_person_can_decide_only_once(jobs_db, second):
    row = ask_for(jobs_db, 5000)
    assert approvals.decide(jobs_db, row["id"], "approved", "ravi")
    assert approvals.decide(jobs_db, row["id"], second, "meera") is None
    assert approvals.decide(jobs_db, "apr_unknown", "approved", "ravi") is None
    assert approvals.find(jobs_db, row["id"])["decided_by"] == "person:ravi"
    assert jobs_db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 1


def test_person_the_job_holds_no_amount(jobs_db):
    row = ask_for(jobs_db, 5000)
    approvals.decide(jobs_db, row["id"], "approved", "ravi")
    assert jobs.claim(jobs_db, 60).payload == {"ticket_id": "ticket_1", "refund": row["id"]}


@pytest.mark.parametrize("status", ["pending", "declined", "paid", "failed"])
def test_pay_needs_an_approved_row(jobs_db, status):
    row = ask_for(jobs_db, 5000)
    with jobs_db:
        jobs_db.execute("UPDATE refunds SET status = ?", (status,))
    with pytest.raises(ValueError, match="not approved"):
        asyncio.run(approvals.pay(jobs_db, None, approvals.find(jobs_db, row["id"])))


def test_pay_the_order_has_changed_since_the_approval(refund, bank, work, jobs_db):
    """Two tickets ask for the same order, and a colleague approves both."""
    for ticket in ("ticket_41", "ticket_42"):
        refund("ord_0081", 1200, ticket)
    for row in jobs_db.execute("SELECT id FROM refunds").fetchall():
        approvals.decide(jobs_db, row["id"], "approved", "ravi")
    assert work() == ["done", "done"] and bank("ord_0081") == [1200]
    assert sorted(row["status"] for row in jobs_db.execute("SELECT status FROM refunds")) == ["failed", "paid"]
    loser = jobs_db.execute("SELECT ticket_id FROM refunds WHERE status = 'failed'").fetchone()[0]
    with pytest.raises(ToolError, match="less than this amount is left"):
        refund("ord_0081", 1200, loser)


def test_pay_a_lost_answer_is_still_one_refund(refund, bank, work, jobs_db, monkeypatch):
    refund("ord_0061", 1050, "ticket_51")
    [row] = jobs_db.execute("SELECT * FROM refunds").fetchall()
    approvals.decide(jobs_db, row["id"], "approved", "ravi")
    real, lost = CRMClient.refund, []

    async def lose_the_first(self, *args):
        answer = await real(self, *args)
        if not lost:
            lost.append(1)
            raise httpx.ReadTimeout("planned")
        return answer
    monkeypatch.setattr(CRMClient, "refund", lose_the_first)
    assert work() == ["queued", "done"] and bank("ord_0061") == [1050]
    assert approvals.find(jobs_db, row["id"])["status"] == "paid"


def test_pay_a_problem_with_our_login_does_not_end_the_refund(jobs_db):
    class Orders:
        async def refund(self, *_):
            request = httpx.Request("POST", "http://orders")
            raise httpx.HTTPStatusError("x", request=request, response=httpx.Response(403, request=request))
    row = ask_for(jobs_db, 500)
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(approvals.pay(jobs_db, Orders(), row))
    assert approvals.find(jobs_db, row["id"])["status"] == "approved"


@pytest.mark.parametrize("status", [429, 503])
def test_tool_a_busy_server_leaves_the_refund_open(refund, jobs_db, monkeypatch, status):
    """The money may be on its way. So the tool must not say "nothing was paid", and the row stays approved."""
    async def busy(*_):
        request = httpx.Request("POST", "http://orders")
        raise httpx.HTTPStatusError("x", request=request, response=httpx.Response(status, request=request))
    monkeypatch.setattr(CRMClient, "refund", busy)
    with pytest.raises(httpx.HTTPStatusError):
        refund("ord_0001", 5, "ticket_61")
    assert jobs_db.execute("SELECT status FROM refunds").fetchone()[0] == "approved"


def test_pay_sends_order_amount_and_key_of_the_row(jobs_db):
    sent = []

    class Orders:
        async def refund(self, *args):
            sent.append(args)
            return {"id": "ref_1"}
    row = ask_for(jobs_db, 500, "k77")
    asyncio.run(approvals.pay(jobs_db, Orders(), row))
    assert sent == [("ord_0001", 500, "k77000000000")]


def test_job_the_order_belongs_to_somebody_else_by_now(refunds, bank, work, jobs_db):
    row = ask_for(jobs_db, 1400, order="ord_0102")  # an order of cust_002 in a row of cust_001
    approvals.decide(jobs_db, row["id"], "approved", "ravi")
    assert work() == ["queued"] * 4 + ["dead"] and bank("ord_0102") == []


def test_job_after_a_crash_finds_the_refund_paid(refund, jobs_db):
    import worker
    refund("ord_0001", 7, "ticket_71")
    [row] = jobs_db.execute("SELECT * FROM refunds").fetchall()
    job = jobs.Job(row["id"], "refund", {"ticket_id": "ticket_71", "refund": row["id"]}, 2, "x")
    done = asyncio.run(worker.pay_approved(worker.Tools(None, None, None, jobs_db), job))
    assert done == {"refund": "paid", "order_id": "ord_0001", "amount_inr": 7}


def test_person_the_payment_joins_the_trace_of_the_decision(jobs_db, spans):
    from tracing import span
    row = ask_for(jobs_db, 5000)
    with span("approve"):
        approvals.decide(jobs_db, row["id"], "approved", "ravi")
    assert jobs.claim(jobs_db, 60).trace.startswith("00-")


def test_job_the_shop_hears_about_the_payment(refund, work, jobs_db):
    refund("ord_0221", 1100, "ticket_81")
    [row] = jobs_db.execute("SELECT * FROM refunds").fetchall()
    approvals.decide(jobs_db, row["id"], "approved", "ravi")
    work(callback_url="http://127.0.0.1:9/nobody")
    news = json.loads(jobs_db.execute("SELECT payload FROM jobs WHERE kind = 'callback'").fetchone()[0])
    assert news["type"] == "refund.done" and news["data"]["ticket_id"] == "ticket_81"
    assert news["data"]["result"] == {"refund": "paid", "order_id": "ord_0221", "amount_inr": 1100}


def test_person_the_list_shows_what_waits(jobs_db, capsys):
    row = ask_for(jobs_db, 5000)
    ask_for(jobs_db, 10, "small")
    approvals.main([])
    assert capsys.readouterr().out.split() == [row["id"], "ticket_1", "cust_001", "ord_0001", "INR", "5000", "pending"]
    approvals.main(["approve", row["id"]])
    approvals.main([])
    assert "approved" in (out := capsys.readouterr().out) and "Nothing waits." in out
    approvals.main(["all"])
    assert capsys.readouterr().out.count("approved") == 2
