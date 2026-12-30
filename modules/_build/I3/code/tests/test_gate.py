"""Step 2: the gate alone, without a server."""
import asyncio

import pytest

from reliability import Full, Gate


async def visit(gate, seen, stay=0.02):
    async with gate:
        seen["now"] = seen.get("now", 0) + 1
        seen["most"] = max(seen.get("most", 0), seen["now"])
        await asyncio.sleep(stay)
        seen["now"] -= 1


def test_gate_never_lets_more_than_running_in():
    async def go():
        gate, seen = Gate(3, 7), {}
        await asyncio.gather(*(visit(gate, seen) for _ in range(10)))
        return seen["most"]
    assert asyncio.run(go()) == 3


def test_gate_says_no_at_once_when_all_places_are_taken():
    async def go():
        gate, seen = Gate(2, 1), {}
        inside = [asyncio.create_task(visit(gate, seen, 0.3)) for _ in range(3)]
        await asyncio.sleep(0.01)
        async with asyncio.timeout(0.1):  # it must not wait
            with pytest.raises(Full):
                async with gate:
                    pass
        await asyncio.gather(*inside)
    asyncio.run(go())


def test_gate_is_free_again_afterwards():
    async def go():
        gate = Gate(2, 1)
        for _ in range(3):
            results = await asyncio.gather(*(visit(gate, {}) for _ in range(5)), return_exceptions=True)
            assert sum(isinstance(r, Full) for r in results) == 2
        assert gate.inside == 0
    asyncio.run(go())


def test_gate_a_failure_inside_gives_the_place_back():
    async def go():
        gate = Gate(1, 0)
        for _ in range(3):
            with pytest.raises(ValueError):
                async with gate:
                    raise ValueError
        assert gate.inside == 0
    asyncio.run(go())


def test_gate_who_gives_up_waiting_leaves_the_queue():
    async def go():
        gate = Gate(1, 1)
        first = asyncio.create_task(visit(gate, {}, 0.2))
        await asyncio.sleep(0.01)
        for _ in range(3):  # each one waits, gives up, and must not keep the only waiting place
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.01), gate:
                    pass
        assert gate.inside == 1
        await first
        async with asyncio.timeout(0.1), gate:
            pass
        assert gate.inside == 0
    asyncio.run(go())


def test_gate_first_come_first_served():
    async def go():
        gate, order = Gate(1, 5), []

        async def one(number):
            async with gate:
                order.append(number)
                await asyncio.sleep(0.005)
        await asyncio.gather(*(one(n) for n in range(5)))
        return order
    assert asyncio.run(go()) == [0, 1, 2, 3, 4]
