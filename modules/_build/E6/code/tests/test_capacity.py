"""Step 3: how much fits, and what runs out first."""
import pytest

from capacity import LIMITS, Load, first, used

COURSE = Load(per_second=5, seconds=12, input=4000, output=500)


def test_little():
    assert COURSE.in_flight == 60


def test_what_counts_in_a_minute():
    assert COURSE.per_minute() == {"requests": 300, "input tokens": 1_200_000, "output tokens": 150_000}


def test_cached_tokens_do_not_count():
    assert Load(5, 12, 4000, 500, cached=0.8).per_minute()["input tokens"] == pytest.approx(240_000)


def test_shares_of_the_first_tier():
    assert used(COURSE, "Start") == pytest.approx({"requests": 0.075, "input tokens": 0.6, "output tokens": 0.375})


def test_input_tokens_run_out_first():
    assert first(COURSE, "Start") == ("input tokens", pytest.approx(1 / 0.6))


def test_with_a_cache_it_is_the_output():
    assert first(Load(5, 12, 4000, 500, cached=0.8), "Start") == ("output tokens", pytest.approx(1 / 0.375))


def test_few_slots_run_out_before_any_token_limit():
    name, times = first(COURSE, "Scale", slots=40)
    assert name == "worker slots" and times == pytest.approx(40 / 60)


def test_ten_times_the_load_does_not_fit_without_a_cache():
    assert first(Load(50, 12, 4000, 500), "Scale")[1] < 1 < first(Load(50, 12, 4000, 500, cached=0.8), "Scale")[1]


def test_limits_grow_with_the_tier():
    assert all(a < b < c for a, b, c in zip(*LIMITS.values()))
