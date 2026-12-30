"""Step 2: which failures are temporary, and when to stop asking."""
import anthropic
import httpx2
import pytest

from gateway import Breaker, healthy, temporary, why
from local_model import CannotDo, ProviderDown
from spend import OverBudget

REQUEST = httpx2.Request("POST", "http://claude")


def status(code: int, kind=anthropic.APIStatusError) -> anthropic.APIStatusError:
    return kind("the customer wrote: my card is 4111", response=httpx2.Response(code, request=REQUEST), body=None)


@pytest.mark.parametrize("e", [
    status(429, anthropic.RateLimitError), status(500), status(502), status(504), status(529),
    anthropic.APIConnectionError(request=REQUEST), anthropic.APITimeoutError(request=REQUEST),
    httpx2.RemoteProtocolError("x"), TimeoutError(), ProviderDown("status 503")])
def test_another_model_may_do_better(e):
    assert temporary(e)


@pytest.mark.parametrize("e", [
    status(400), status(401), status(403), status(404), status(429, anthropic.EnforcedSpendLimitReachedError),
    status(429, anthropic.ContractSpendLimitReachedError), OverBudget(), CannotDo("no tools")])
def test_another_model_changes_nothing(e):
    assert not temporary(e)


@pytest.mark.parametrize("e, well", [(status(429, anthropic.RateLimitError), True), (status(400), True),
                                     (status(529), False), (TimeoutError(), False), (ProviderDown("x"), False)])
def test_too_many_requests_do_not_mean_a_sick_model(e, well):
    assert healthy(e) is well


def test_the_reason_never_quotes_a_customer():
    assert why(status(529)) == "529" and why(TimeoutError("4111")) == "TimeoutError" and why(CannotDo("no tools")) == "no tools"


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def breaker(clock):
    return Breaker(threshold=3, cooldown=30, clock=clock)


def fail(breaker, times):
    for _ in range(times):
        breaker.record(False)


def test_breaker_opens_at_the_threshold(breaker):
    fail(breaker, 2)
    assert breaker.allow()
    fail(breaker, 1)
    assert not breaker.allow()


def test_breaker_one_success_starts_the_count_again(breaker):
    fail(breaker, 2)
    breaker.record(True)
    fail(breaker, 2)
    assert breaker.allow()


def test_breaker_lets_one_test_through_after_the_cooldown(breaker, clock):
    fail(breaker, 3)
    clock.now = 29.9
    assert not breaker.allow()
    clock.now = 30
    assert [breaker.allow() for _ in range(5)] == [True, False, False, False, False]


def test_breaker_closes_after_a_good_test(breaker, clock):
    fail(breaker, 3)
    clock.now = 30
    assert breaker.allow()
    breaker.record(True)
    assert all(breaker.allow() for _ in range(5))
    fail(breaker, 2)
    assert breaker.allow()  # the old failures are forgotten


def test_breaker_waits_again_after_a_bad_test(breaker, clock):
    fail(breaker, 3)
    clock.now = 30
    assert breaker.allow()
    clock.now = 35
    fail(breaker, 1)
    clock.now = 64
    assert not breaker.allow()
    clock.now = 65
    assert breaker.allow()


def test_breaker_a_test_that_never_reports_does_not_lock_the_model_out(breaker, clock):
    fail(breaker, 3)
    clock.now = 30
    assert breaker.allow()  # and then its customer goes away
    clock.now = 60
    assert breaker.allow()
