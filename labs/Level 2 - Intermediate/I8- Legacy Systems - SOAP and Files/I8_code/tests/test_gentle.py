"""Challenge: protect the old warehouse from all of our customers."""
import asyncio

import pytest
import warehouse

if not hasattr(warehouse, "gentle"):
    pytest.skip("the challenge is not done yet", allow_module_level=True)


class Old:
    """A slow system that counts."""

    def __init__(self):
        self.asked, self.now, self.most, self.fail, self.time = [], 0, 0, 0, 0.0

    async def stock(self, sku):
        self.asked.append(sku)
        self.now += 1
        self.most = max(self.most, self.now)
        try:
            await asyncio.sleep(0.01)
            if self.fail:
                self.fail -= 1
                raise warehouse.VendorError("busy")
            return len(self.asked)
        finally:
            self.now -= 1


def run(work):
    old = Old()

    async def go():
        async with asyncio.timeout(5):
            return await work(old, warehouse.gentle(old.stock, clock=lambda: old.time))
    return asyncio.run(go()), old


def test_fifty_callers_are_one_question():
    async def work(old, ask):
        return await asyncio.gather(*(ask("SKU-1") for _ in range(50)))
    answers, old = run(work)
    assert answers == [1] * 50 and old.asked == ["SKU-1"]


def test_at_most_two_at_once():
    async def work(old, ask):
        await asyncio.gather(*(ask(f"SKU-{n}") for n in range(9)))
    _, old = run(work)
    assert len(old.asked) == 9 and old.most == 2


def test_after_thirty_seconds_it_asks_again():
    async def work(old, ask):
        first = await ask("SKU-1")
        old.time = 29
        second = await ask("SKU-1")
        old.time = 30
        return first, second, await ask("SKU-1")
    assert run(work)[0] == (1, 1, 2)


def test_a_failure_is_not_remembered():
    async def work(old, ask):
        old.fail = 1
        both = await asyncio.gather(ask("SKU-1"), ask("SKU-1"), return_exceptions=True)
        return both, await ask("SKU-1")
    (both, later), old = run(work)
    assert all(isinstance(e, warehouse.VendorError) for e in both) and later == 2 and len(old.asked) == 2


def test_one_caller_gives_up_and_the_others_do_not():
    async def work(old, ask):
        first, second = asyncio.create_task(ask("SKU-1")), asyncio.create_task(ask("SKU-1"))
        await asyncio.sleep(0)
        first.cancel()
        return await second
    answer, old = run(work)
    assert answer == 1 and len(old.asked) == 1

