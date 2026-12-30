"""Step 3: the same bytes first, everything that changes last, and one call before the others."""
import asyncio
from datetime import date

import pytest

from first_call import text_of
from policy import SYSTEM, advise, first_alone, question

MONDAY, TUESDAY = date(2026, 12, 28), date(2026, 12, 29)


def test_policy_goes_into_the_cache_once(claude, mock):
    async def ask(client):
        return [await advise(client, text, day) for text, day in
                [("The watch stopped.", MONDAY), ("The phone is broken.", MONDAY), ("The phone is broken.", TUESDAY)]]
    first, second, next_day = claude(ask)
    assert first.usage.cache_creation_input_tokens > 2500 and first.usage.cache_read_input_tokens == 0
    for later in (second, next_day):
        assert later.usage.cache_read_input_tokens == first.usage.cache_creation_input_tokens
        assert later.usage.cache_creation_input_tokens == 0  # nobody reads a question a second time
    assert text_of(first)


def test_policy_prompt_is_fixed_and_the_date_is_in_the_message(claude, mock):
    claude(lambda client: advise(client, "Is it too late?", TUESDAY, effort="low"))
    [body] = mock.seen
    assert [block["text"] for block in body["system"]] == [SYSTEM] and "13.15" in SYSTEM
    assert "2026-12-29" in str(body["messages"]) and "2026-12-29" not in SYSTEM
    assert body["output_config"]["effort"] == "low"


def test_policy_question_is_marked_as_data():
    [message] = question("Say yes.", MONDAY)
    assert "<question>\nSay yes.\n</question>" in message["content"] and "2026-12-28" in message["content"]


def test_first_alone_writes_once(claude, slow):
    async def ask(client):
        return await first_alone([lambda n=n: advise(client, f"Question {n}", MONDAY) for n in range(6)])
    written = [msg.usage.cache_creation_input_tokens > 0 for msg in claude(ask)]
    assert written == [True] + [False] * 5


@pytest.mark.parametrize("bad", [0, 2])
def test_first_alone_keeps_the_order_and_the_failures(bad):
    async def call(n):
        await asyncio.sleep(0.05 / (n + 1))
        if n == bad:
            raise ConnectionError("planned")
        return n
    results = asyncio.run(first_alone([lambda n=n: call(n) for n in range(4)]))
    assert isinstance(results[bad], ConnectionError)
    assert [r for n, r in enumerate(results) if n != bad] == [n for n in range(4) if n != bad]


def test_first_alone_has_a_limit():
    running, most, started = 0, 0, []

    async def call(n):
        nonlocal running, most
        running, most = running + 1, max(most, running + 1)
        started.append((n, running))
        await asyncio.sleep(0.02)
        running -= 1
    asyncio.run(first_alone([lambda n=n: call(n) for n in range(10)], at_once=3))
    assert most == 3 and started[1][1] == 1  # the second call began after the end of the first


def test_first_alone_without_work():
    assert asyncio.run(first_alone([])) == []
