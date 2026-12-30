"""Challenge: the time after the outage."""
import pytest

import recovery

if recovery.catch_up(1, 24, 12, 600) is ...:  # the starter returns ... from every function
    pytest.skip("the challenge is not solved yet", allow_module_level=True)


def test_new_tickets_keep_coming():
    assert recovery.catch_up(1, 24, 12, 600) == pytest.approx(600)  # 600 are waiting, 2 per second leave, 1 arrives


@pytest.mark.parametrize("slots", [12, 6])
def test_no_spare_capacity_means_never(slots):
    assert recovery.catch_up(1, slots, 12, 600) is None


@pytest.mark.parametrize("slots", [24, 12, 1])
def test_no_outage_no_queue(slots):
    assert recovery.catch_up(1, slots, 12, 0) == 0


def test_the_rate_limit_makes_more_slots_useless():
    assert recovery.catch_up(1, 1000, 12, 600, most=1.5) == pytest.approx(1200)
    assert recovery.catch_up(1, 1000, 12, 600, most=1) is None


def test_slots_for_the_course_example():
    assert recovery.slots_for(1, 12, 600, 600) == 24
    assert recovery.slots_for(1, 12, 600, 900) == 20


def test_exactly_enough_is_enough():
    assert 0.3 * 10 == 3 and recovery.slots_for(0.1, 10, 600, 300) == 3  # 0.1 + 0.2 is a little more than 0.3


def test_the_result_is_the_smallest_one():
    for per_second, seconds, outage, within in [(0.3, 7, 600, 500), (2, 11, 300, 1000), (0.1, 3, 60, 7), (1.7, 12, 600, 900)]:
        slots = recovery.slots_for(per_second, seconds, outage, within)
        assert recovery.catch_up(per_second, slots, seconds, outage) <= within * (1 + 1e-9)
        fewer = recovery.catch_up(per_second, slots - 1, seconds, outage)
        assert fewer is None or fewer > within


def test_sometimes_no_number_is_enough():
    assert recovery.slots_for(1, 12, 600, 600, most=1.9) is None
    assert recovery.slots_for(1, 12, 600, 600, most=2) == 24
