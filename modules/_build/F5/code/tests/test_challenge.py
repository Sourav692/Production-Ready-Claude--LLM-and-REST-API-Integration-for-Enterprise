import asyncio
import time

import pytest

limit = pytest.importorskip("limit", reason="the challenge file does not exist yet")


async def hold(slots, seconds: float, log: list) -> None:
    async with slots.slot():
        log.append(1)
        await asyncio.sleep(seconds)
        log.append(-1)


def most_at_once(log: list) -> int:
    now = most = 0
    for step in log:
        now += step
        most = max(most, now)
    return most


def test_never_more_than_size_at_once():
    async def go():
        slots, log = limit.Slots(3, 5), []
        await asyncio.gather(*(hold(slots, 0.02, log) for _ in range(12)))
        return log
    log = asyncio.run(go())
    assert len(log) == 24 and most_at_once(log) == 3


def test_full_after_the_wait():
    async def go():
        slots = limit.Slots(1, 0.1)
        busy = asyncio.create_task(hold(slots, 1, []))
        await asyncio.sleep(0.01)
        start = time.monotonic()
        with pytest.raises(limit.Full):
            await hold(slots, 0, [])
        busy.cancel()
        return time.monotonic() - start
    assert 0.08 < asyncio.run(go()) < 0.5


async def usable(slots) -> None:
    async with asyncio.timeout(1):
        await hold(slots, 0, [])


def test_slot_is_free_again_after_an_error():
    async def go():
        slots = limit.Slots(1, 0.1)
        with pytest.raises(ValueError):
            async with slots.slot():
                raise ValueError
        await usable(slots)
    asyncio.run(go())


def test_slot_is_free_again_after_the_reader_left():
    async def go():
        slots = limit.Slots(1, 0.1)
        task = asyncio.create_task(hold(slots, 10, []))
        await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await usable(slots)
    asyncio.run(go())


def test_waiting_and_giving_up_leaves_no_trace():
    async def go():
        slots = limit.Slots(1, 0.02)
        busy = asyncio.create_task(hold(slots, 0.1, []))
        await asyncio.sleep(0.01)
        for _ in range(3):
            with pytest.raises(limit.Full):
                await hold(slots, 0, [])
        await busy
        log = []
        await asyncio.gather(*(hold(slots, 0.001, log) for _ in range(4)))
        return most_at_once(log)
    assert asyncio.run(go()) == 1


def test_a_timeout_inside_the_slot_is_not_full():
    async def go():
        async with limit.Slots(1, 1).slot():
            raise TimeoutError
    with pytest.raises(TimeoutError):
        asyncio.run(go())
