"""The challenge: retry_budget.py."""
import asyncio

import httpx
import pytest

retry_budget = pytest.importorskip("retry_budget", reason="the challenge is not done yet")

from crm_client import CRMClient  # noqa: E402

RetryBudget = retry_budget.RetryBudget


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    async def now(_):
        pass
    monkeypatch.setattr("crm_client.asyncio.sleep", now)


def lookups(number, answers, budget):
    """Look up `number` orders. answers(n) is the status of request n. Gives (requests sent, lookups that worked)."""
    sent, worked = 0, 0

    def handle(request):
        nonlocal sent
        sent += 1
        return httpx.Response(answers(sent), json={"id": "ord_0001"})

    async def go():
        nonlocal worked
        async with httpx.AsyncClient(base_url="http://orders", transport=httpx.MockTransport(handle)) as http:
            crm = CRMClient(http, retries=budget)
            for _ in range(number):
                try:
                    await crm.get_order("ord_0001")
                    worked += 1
                except httpx.HTTPStatusError:
                    pass
    asyncio.run(go())
    return sent, worked


def test_without_a_budget_an_outage_gets_four_times_the_traffic():
    assert lookups(100, lambda n: 503, None) == (400, 0)


def test_budget_in_a_long_outage_adds_about_a_tenth():
    sent, _ = lookups(1000, lambda n: 503, RetryBudget())
    assert 1090 <= sent <= 1115


def test_budget_a_short_problem_is_repaired_as_before():
    assert lookups(100, lambda n: 503 if n <= 3 else 200, RetryBudget()) == (103, 100)


def test_budget_rare_failures_are_all_repaired():
    assert lookups(200, lambda n: 503 if n % 20 == 0 else 200, RetryBudget())[1] == 200


def test_budget_comes_back_after_an_outage():
    budget = RetryBudget()
    lookups(50, lambda n: 503, budget)
    assert not budget.spend()
    lookups(100, lambda n: 200, budget)
    assert budget.spend()


def test_budget_does_not_grow_without_end():
    budget = RetryBudget(share=0.1, most=10)
    for _ in range(10_000):
        budget.earn()
    assert sum(budget.spend() for _ in range(100)) == 10


def test_budget_a_refusal_costs_nothing():
    budget = RetryBudget(share=0, most=1)
    lookups(5, lambda n: 404, budget)
    assert budget.spend()
