"""Challenge: a bank without idempotency keys."""
import asyncio
import sqlite3

import httpx
import pytest

pytest.importorskip("pay_once", reason="the challenge is not written yet")
import old_bank
from pay_once import NeedsPerson, pay_once


@pytest.fixture
def bank():
    old_bank.app.state.payments, old_bank.app.state.plan, old_bank.app.state.blind = [], [], False
    return old_bank.app.state


@pytest.fixture
def db(tmp_path):
    return sqlite3.connect(tmp_path / "payments.db")


def pay(db, amount=100, reference="ticket_1/ord_0001", times=1, transport=None):
    async def go():
        async with httpx.AsyncClient(transport=transport or httpx.ASGITransport(old_bank.app), base_url="http://bank") as http:
            return await asyncio.gather(*(pay_once(db, http, reference, amount) for _ in range(times)),
                                        return_exceptions=times > 1)
    return asyncio.run(go())


def test_pays_once_and_remembers(db, bank):
    assert pay(db) == pay(db) == ["paid"] and len(bank.payments) == 1


def test_lost_answer_is_found_at_the_bank(db, bank):
    bank.plan = ["lost"]
    assert pay(db) == ["paid"] and len(bank.payments) == 1


def test_never_sends_again_if_the_bank_does_not_show_it(db, bank):
    bank.plan = ["never_arrived"]
    for _ in range(2):
        with pytest.raises(NeedsPerson):
            pay(db)
    assert bank.payments == []


def test_a_late_payment_is_found_by_the_next_run(db, bank):
    bank.plan, bank.blind = ["lost"], True
    with pytest.raises(NeedsPerson):
        pay(db)
    bank.blind = False
    assert pay(db) == ["paid"] and len(bank.payments) == 1


def test_killed_between_sending_and_saving(db, bank):
    class Killed(BaseException):
        pass

    class Dies(httpx.ASGITransport):
        async def handle_async_request(self, request):
            await super().handle_async_request(request)
            raise Killed
    with pytest.raises(Killed):
        pay(db, transport=Dies(old_bank.app))
    assert pay(db) == ["paid"] and len(bank.payments) == 1


def test_a_clear_no_is_final(db, bank):
    bank.plan = ["refused"]
    assert pay(db) == pay(db) == ["refused"] and bank.payments == []


def test_two_workers_send_once(db, bank):
    results = pay(db, times=5)
    assert len(bank.payments) == 1 and results.count("paid") >= 1
    assert all(r == "paid" or isinstance(r, NeedsPerson) for r in results)


def test_another_amount_for_the_same_reference(db, bank):
    pay(db)
    with pytest.raises(ValueError):
        pay(db, amount=200)
    assert len(bank.payments) == 1


def test_the_bank_shows_another_amount(db, bank):
    bank.payments = [old_bank.Payment(reference="ticket_1/ord_0001", amount=999)]
    bank.plan = ["never_arrived"]
    with pytest.raises(NeedsPerson):
        pay(db)
