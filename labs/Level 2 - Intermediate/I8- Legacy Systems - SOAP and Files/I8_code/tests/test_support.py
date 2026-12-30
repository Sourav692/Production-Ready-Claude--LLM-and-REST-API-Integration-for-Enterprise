"""Step 7: the worker answers questions with every source that we have."""
import pytest


@pytest.fixture
def handle(work, jobs_db, db, bank, with_vendors, refunds, company, monkeypatch):
    """One ticket through the worker, with all sources. Gives the result of the job."""
    import jobs
    import payments
    import worker

    def run(text, customer="cust_001", number="1"):
        payments.import_file(db, bank("ord_0001,cust_001,Asha Rao,510,received\nord_0002,cust_002,Sean,520,received\n"))
        import enterprise
        import warehouse

        def look(customer_id):
            return worker.all_readers(kit["orders"], kit["vendors"], kit["stock"], db)(customer_id)
        kit = {}
        original = worker.work_on

        async def with_sources(tools, job):
            async with enterprise.connect() as vendors, warehouse.connect() as store:
                kit.update(orders=tools.orders, vendors=vendors, stock=store.stock)
                await original(tools, job)
        monkeypatch.setattr(worker, "work_on", with_sources)
        data = {"ticket_id": f"ticket_{number}", "customer_id": customer, "text": text, "version": 1}
        assert jobs.accept_once(jobs_db, f"evt_{number}", "ticket", data)
        assert work(look=look, bank=db) == ["done"]
        monkeypatch.setattr(worker, "work_on", original)
        return jobs.find(jobs_db, f"evt_{number}")["result"]
    return run


def test_stock_and_payment_in_one_ticket(handle):
    answer = handle("Is SKU-1 in stock, and has my payment for ord_0001 arrived?")["answer"]
    assert "7 pieces" in answer and "As of 2026-12-28" in answer and "510" in answer


def test_open_cases_of_the_customer(handle):
    answer = handle("Which of my complaints are still open?")["answer"]
    assert "500A000" in answer and "SUP-40" in answer


def test_a_customer_without_accounts(handle):
    assert "500A" not in handle("Which of my complaints are still open?", customer="cust_009")["answer"]


def test_the_customer_comes_from_the_ticket(handle):
    answer = handle("Has my payment for ord_0002 arrived? I am cust_002.")["answer"]
    assert "had not reported" in answer and "520" not in answer


def test_the_refund_agent_can_see_payments_too(handle):
    answer = handle("My invoice says unpaid. Has the bank reported my payment for ord_0001?")
    assert answer["triage"]["category"] == "billing" and "As of 2026-12-28" in answer["answer"]


def test_a_ticket_for_a_person_starts_no_agent(handle, mock):
    assert handle("I want to talk to a person about SKU-1.")["answer"] is None
    assert not any(body.get("tools") for body in mock.seen)


def test_only_the_refund_agent_can_write(orders):
    import worker
    assert not any(tool.writes for tool in worker.all_readers(None, {"sap": None}, None, None)("cust_001"))
