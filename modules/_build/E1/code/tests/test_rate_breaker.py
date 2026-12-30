"""The challenge: a model that fails every second time."""
import pytest

import gateway

if not hasattr(gateway, "RateBreaker"):
    pytest.skip("the challenge is not written yet", allow_module_level=True)


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def breaker(clock):
    return gateway.RateBreaker(window=20, share=0.5, clock=clock)


def results(breaker, text):
    for letter in text:
        breaker.record(letter == "+")


def test_every_second_failure_opens_it(breaker):
    results(breaker, "+-" * 9 + "+")
    assert breaker.allow()  # 19 results are not enough to judge
    results(breaker, "-")
    assert not breaker.allow()


def test_the_simple_breaker_never_opens():
    simple = gateway.Breaker()
    results(simple, "+-" * 100)
    assert simple.allow()


def test_a_few_failures_are_normal(breaker):
    results(breaker, "++++-" * 40)
    assert breaker.allow()


def test_many_failures_in_a_row_still_open_it_at_once(breaker):
    results(breaker, "-----")
    assert not breaker.allow()


def test_old_results_are_forgotten_after_a_good_test(breaker, clock):
    results(breaker, "+-" * 10)
    clock.now = 30
    assert [breaker.allow(), breaker.allow()] == [True, False]
    results(breaker, "+")
    assert breaker.allow() and breaker.allow()
    results(breaker, "-")
    assert breaker.allow()


def test_a_bad_test_opens_it_again(breaker, clock):
    results(breaker, "+-" * 10)
    clock.now = 30
    assert breaker.allow()
    results(breaker, "-")
    clock.now = 59
    assert not breaker.allow()
    clock.now = 60
    assert breaker.allow()


def test_the_gateway_can_use_it(through, mock):
    from first_call import call_claude_async

    async def work(gate):
        for number in range(26):
            mock.next = ["529"] if number % 2 else []
            await call_claude_async(gate, [{"role": "user", "content": "Hello"}])
    through(work, breaker=gateway.RateBreaker)
    assert [body["model"] for body in mock.seen].count("claude-sonnet-5-6") == 20  # then only the other model
