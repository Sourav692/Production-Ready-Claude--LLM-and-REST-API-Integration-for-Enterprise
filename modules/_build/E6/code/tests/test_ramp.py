"""Step 4: load at a fixed speed, and honest times."""
import asyncio
import time

import pytest

import ramp


def run(rate, seconds, one):
    return asyncio.run(asyncio.wait_for(ramp.fire(rate, seconds, one), 15))


async def quick():
    first = asyncio.get_running_loop().time()
    await asyncio.sleep(0.2)
    return first, "done"


def test_number_of_requests():
    results, _ = run(50, 0.4, quick)
    assert len(results) == 20 and {r.end for r in results} == {"done"}


def test_slow_answers_do_not_slow_down_the_load():
    starts = []

    async def one():
        starts.append(time.monotonic())
        await asyncio.sleep(1)
        return None, "done"

    run(20, 0.5, one)
    assert len(starts) == 10 and 0.35 < max(starts) - min(starts) < 0.9  # one after the other would take 9 seconds


def test_littles_law_in_a_real_run():
    results, in_flight = run(40, 1.6, quick)
    assert in_flight > 4
    assert in_flight == pytest.approx(40 * sum(r.total for r in results) / len(results), rel=0.25)


def test_our_own_delay_counts_as_waiting():
    """The first request blocks our whole program for half a second. The others were due in this time."""
    calls = []

    async def one():
        calls.append(1)
        if len(calls) == 1:
            time.sleep(0.5)
        return asyncio.get_running_loop().time(), "done"

    results, _ = run(50, 0.2, one)
    assert sum(r.total > 0.25 for r in results) >= 8


def test_first_words_come_before_the_end():
    results, _ = run(20, 0.2, quick)
    assert all(0 < r.first < r.total for r in results)


def test_no_first_words():
    async def one():
        return None, "503"

    results, _ = run(20, 0.1, one)
    assert [(r.first, r.end) for r in results] == [(None, "503")] * 2
