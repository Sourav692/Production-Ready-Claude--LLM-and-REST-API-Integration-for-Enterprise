"""Steps 2 and 3: the key or the signature says which shop it is, and everything that we keep belongs to one shop."""
import json
import logging

import pytest

import jobs
import tenants
from webhook import signed_headers

SONNET, OPUS = "claude-sonnet-5-6", "claude-opus-5-6"
MINE = {"demo_shop": "INR 510", "second_shop": "INR 7010"}  # ord_0001 of each shop


@pytest.fixture
def ask(shops):
    def run(shop, /, question="How much was ord_0001?", headers=None, **body):
        r = shops.web.post("/v1/ask", json={"customer_id": "cust_001", "question": question, **body},
                           headers={"Authorization": f"Bearer {shops.keys[shop]}", **(headers or {})})
        assert r.status_code == 200, r.text
        return r.json()["answer"]
    return run


@pytest.fixture
def send(shops):
    def run(shop, event_id="evt_1", text="The app does not work.", secret=None, **more):
        body = json.dumps({"type": "ticket.created", "data": {"ticket_id": "ticket_1", "customer_id": "cust_001", "text": text},
                           **more}).encode()
        return shops.web.post("/v1/webhooks/tickets", content=body,
                              headers=signed_headers(secret or shops.secrets[shop], event_id, body))
    return run


@pytest.fixture
def status(shops):
    return lambda shop, event_id="evt_1": shops.web.get(f"/v1/jobs/{event_id}", headers={"Authorization": f"Bearer {shops.keys[shop]}"})


# Step 2

@pytest.mark.parametrize("shop", MINE)
def test_key_each_shop_gets_its_own_order(ask, shop):
    assert MINE[shop] in ask(shop)


@pytest.mark.parametrize("lie", [{"tenant": "demo_shop"}, {"shop": "demo_shop"}, {"headers": {"X-Tenant": "demo_shop"}},
                                 {"headers": {"TENANT": "demo_shop"}}])
def test_key_nothing_else_in_the_request_counts(ask, lie):
    assert MINE["second_shop"] in ask("second_shop", **lie)


@pytest.mark.parametrize("header", [None, "Bearer", "Bearer ", "Bearer wrong", "Bearer test-key,second-key", "Bearer demo_shop"])
def test_key_unknown_keys_open_nothing(shops, header):
    r = shops.web.get("/v1/jobs/evt_1", headers={"Authorization": header} if header else {})
    assert r.status_code == 401


def test_key_during_a_change_the_old_one_still_means_the_same_shop(ask, shops, caplog):
    import app
    app.app.state.keys["second_shop"] = b"newer-key,second-key"
    with caplog.at_level(logging.WARNING):
        assert MINE["second_shop"] in ask("second_shop")
    assert "old key in use shop=second_shop" in caplog.text and "second-key" not in caplog.text


def test_key_two_shops_with_the_same_key_stop_the_start(shops, monkeypatch):
    monkeypatch.setenv("SECOND_SHOP_RESOLVEDESK_KEY", "test-key")
    with pytest.raises(ValueError, match="RESOLVEDESK_KEY"):
        tenants.served("RESOLVEDESK_KEY")


def test_setting_of_another_shop_is_never_used_instead(monkeypatch):
    monkeypatch.delenv("SECOND_SHOP_ORDERS_CLIENT_ID", raising=False)
    with pytest.raises(KeyError, match="SECOND_SHOP_ORDERS_CLIENT_ID"):
        tenants.setting("second_shop", "ORDERS_CLIENT_ID")


def test_store_the_policy_of_the_shop_counts(ask, mock, ollama, shops):
    mock.down = {SONNET, OPUS}
    r = shops.web.post("/v1/triage", json={"text": "Order ord_0001 was charged twice."}, headers={"Authorization": "Bearer second-key"})
    assert r.status_code == 200 and len(ollama.seen) == 1
    r = shops.web.post("/v1/triage", json={"text": "Order ord_0001 was charged twice."}, headers={"Authorization": "Bearer test-key"})
    assert r.status_code == 503 and len(ollama.seen) == 1


@pytest.fixture
def stored(monkeypatch):
    """The shops for which a ticket was stored."""
    import app
    found, real = [], app.store
    monkeypatch.setattr(app, "store", lambda shop, *rest: found.append(shop) or real(shop, *rest))
    return found


def test_signature_says_which_shop_has_sent_the_ticket(send, stored):
    assert [send(shop).status_code for shop in MINE] == [202, 202] and stored == list(MINE)


def test_signature_the_name_in_the_event_does_not_count(send, stored):
    assert send("second_shop", tenant="demo_shop").status_code == 202 and stored == ["second_shop"]


def test_signature_of_nobody_is_refused(send):
    from webhook import new_secret
    assert send("second_shop", secret=new_secret()).status_code == 401


# Step 3

def test_store_a_ticket_is_only_in_its_own_shop(send, status):
    assert send("second_shop").json() == {"id": "evt_1", "new": True}
    assert (status("second_shop").status_code, status("demo_shop").status_code) == (200, 404)


def test_store_the_same_event_id_from_both_shops(send, status):
    assert [send(shop).json()["new"] for shop in ("demo_shop", "second_shop", "second_shop")] == [True, True, False]
    assert status("demo_shop").status_code == status("second_shop").status_code == 200


def test_store_the_job_of_another_shop_looks_like_no_job(send, status):
    send("demo_shop")
    assert status("second_shop").json() == status("second_shop", "evt_never").json() == {"detail": "No such job"}


@pytest.mark.parametrize("name, file", [("demo_shop", "x/jobs.db"), ("second_shop", "x/jobs.second_shop.db")])
def test_store_each_shop_has_its_file(name, file):
    assert tenants.file_of("x/jobs.db", name) == file


@pytest.mark.parametrize("name", ["", "third_shop", "../demo_shop"])
def test_store_an_unknown_shop_has_no_file(name):
    with pytest.raises(KeyError):
        tenants.file_of("jobs.db", name)


def test_store_the_same_question_is_answered_for_each_shop(ask):
    assert MINE["demo_shop"] in ask("demo_shop")
    assert MINE["second_shop"] in ask("second_shop")


def test_store_the_same_question_again_costs_nothing(ask, mock):
    first = ask("demo_shop")
    calls = len(mock.seen)
    assert ask("demo_shop") == first and len(mock.seen) == calls


def test_store_another_customer_gets_another_answer(ask, mock):
    ask("demo_shop")
    calls = len(mock.seen)
    assert "INR" not in ask("demo_shop", customer_id="cust_002") and len(mock.seen) > calls


def test_store_another_question_gets_another_answer(ask):
    assert ask("demo_shop") != ask("demo_shop", "How much was ord_0021?")


def test_store_a_failed_lookup_is_not_kept(ask, mock, orders, monkeypatch):
    monkeypatch.setattr("crm_client.CRMClient.RETRYABLE", set())
    with monkeypatch.context() as broken:
        broken.setattr(orders[0].chaos, "fail_rate", 1.0)
        assert "could not check" in ask("demo_shop")
    assert MINE["demo_shop"] in ask("demo_shop")


def test_store_answers_end_and_the_oldest_goes_first():
    from answers import Answers
    now = [0.0]
    answers = Answers(seconds=30, most=2, clock=lambda: now[0])
    answers.put("a", "shop", "1")
    answers.put("b", "shop", "2")
    answers.put("c", "shop", "3")
    assert [answers.get("shop", n) for n in "123"] == [None, "b", "c"]
    now[0] = 30.0
    assert answers.get("shop", "3") is None


def test_store_each_shop_pays_for_itself(ask, tmp_path):
    import spend
    ask("second_shop")
    with spend.connect() as db:
        assert {row[0] for row in spend.report(db, spend.today())} == {"second_shop"}


def test_store_both_shops_share_the_breakers(shops):
    import app
    gate = app.app.state.claude
    second = gate.for_tenant(tenants.TENANTS["second_shop"])
    assert second.breakers is gate.breakers and second.messages is second and gate.tenant.name == "demo_shop"


def test_store_the_same_refund_in_two_shops_is_not_one_refund(refunds, jobs_db):
    """The same ticket ID and order ID. With one key, a shared bank would pay only the first shop."""
    import asyncio

    from crm_client import CRMClient
    from refund_tools import refund_tool
    from token_client import orders_http

    async def ask_for(db):
        async with orders_http(refunds[1]) as http:
            tool = refund_tool(CRMClient(http), "cust_001", "ticket_1", db)
            await tool.run(tool.input(order_id="ord_0201", amount_inr=2000))
        return db.execute("SELECT key FROM refunds").fetchone()[0]
    with jobs.connect(tenant="second_shop") as other:
        assert asyncio.run(ask_for(jobs_db)) != asyncio.run(ask_for(other))


def ticket(n):
    return {"ticket_id": f"ticket_{n}", "customer_id": "cust_001", "text": "x", "version": 1}


def test_store_a_worker_kit_sees_one_shop(work, jobs_db):
    with jobs.connect(tenant="second_shop") as other:
        jobs.accept_once(other, "evt_1", "ticket", ticket(1))
        assert work() == [] and jobs.claim(other, 60).event_id == "evt_1"


def test_supplied_only_the_shop_with_our_systems_gets_them(monkeypatch):
    import worker
    monkeypatch.setenv("CALLBACK_URL", "https://first.example/callbacks")
    monkeypatch.delenv("SECOND_SHOP_CALLBACK_URL", raising=False)
    parts = {"claude": None, "orders": None, "http": None, "db": None, "bank": "our bank", "readers": lambda customer: "our systems"}
    first, second = (worker.kit_for(tenants.TENANTS[shop], **parts) for shop in MINE)
    assert (first.look("cust_001"), first.bank, first.callback_url) == ("our systems", "our bank", "https://first.example/callbacks")
    assert [tool.name for tool in second.look("cust_001")] == ["get_order", "list_orders"]
    assert (second.bank, second.callback_url, second.secret) == (None, "", "")


def test_supplied_the_worker_takes_one_job_of_each_shop_in_turn(jobs_db, monkeypatch):
    import asyncio
    from types import SimpleNamespace

    import worker
    order = []

    async def note_it(kit, job):
        order.append(kit.db.tenant)
        if len(order) == 4:
            raise asyncio.CancelledError
    monkeypatch.setattr(worker, "work_on", note_it)
    with jobs.connect(tenant="second_shop") as other:
        for n in range(5):
            jobs.accept_once(jobs_db, f"evt_{n}", "ticket", ticket(n))
        jobs.accept_once(other, "evt_0", "ticket", ticket(0))
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(worker.keep_working([SimpleNamespace(db=jobs_db), SimpleNamespace(db=other)]))
    assert order == ["demo_shop", "second_shop", "demo_shop", "demo_shop"]
