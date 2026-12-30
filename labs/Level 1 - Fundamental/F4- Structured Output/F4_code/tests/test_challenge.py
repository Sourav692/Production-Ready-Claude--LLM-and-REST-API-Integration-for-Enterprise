import asyncio
from decimal import Decimal

import pytest
from anthropic import AsyncAnthropic

extract = pytest.importorskip("extract", reason="the challenge file does not exist yet")
from repair import RepairFailed  # noqa: E402

TICKET = "Hello. Please refund  1,200.50 for\norder ord_0001. Thank you."


def run(ticket: str):
    async def go():
        async with AsyncAnthropic(timeout=20, max_retries=2) as client:
            return await extract.refund_request(client, ticket)
    return asyncio.run(go())


def made(wants_refund=True, amount="1,200.50", evidence="Please refund 1,200.50 for order ord_0001."):
    return extract.RefundRequest(wants_refund=wants_refund, amount=amount, evidence=evidence)


def test_reads_a_request(mock):
    result = run(TICKET)
    assert result.wants_refund and result.amount == "1,200.50"


def test_no_request(mock):
    result = run("Do you deliver to Nepal?")
    assert (result.wants_refund, result.amount, result.evidence) == (False, None, None)


def test_invented_evidence_is_repaired_once(mock):
    mock.next = ["invent"]
    assert run(TICKET).amount == "1,200.50"
    assert len(mock.seen) == 2


def test_invented_evidence_twice_is_an_error(mock):
    mock.next = ["invent"] * 3
    with pytest.raises(RepairFailed, match="evidence"):
        run(TICKET)
    assert len(mock.seen) == 2


@pytest.mark.parametrize("changes, word", [
    ({}, None),
    ({"amount": None}, None),
    ({"amount": "200.50"}, "amount"),  # part of another number
    ({"amount": "1,200"}, "amount"),
    ({"evidence": "Refund me 1,200.50."}, "evidence"),
    ({"evidence": None, "amount": None}, "evidence"),
    ({"wants_refund": False, "evidence": None}, "amount")])
def test_rules(changes, word):
    problems = extract.rules(made(**changes), TICKET)
    assert problems == [] if word is None else word in " ".join(problems)


@pytest.mark.parametrize("amount, paid, expected", [
    ("1,200.50", "1200.50", "refund"), ("1,200.50", "1200.49", "human"), ("1,20,000", "120000", "refund"),
    (None, "50", "human"), ("0", "50", "human"), ("1.200,50", "5000", "human"), ("12,5", "5000", "human")])
def test_decide(amount, paid, expected):
    assert extract.decide(made(amount=amount), Decimal(paid)) == expected


def test_decide_without_a_request():
    assert extract.decide(made(wants_refund=False), Decimal("5000")) == "nothing"
