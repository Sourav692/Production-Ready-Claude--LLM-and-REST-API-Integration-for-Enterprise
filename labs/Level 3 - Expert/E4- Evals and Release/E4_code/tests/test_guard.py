"""The challenge: roll back without a person."""
import inspect
from collections import Counter

import pytest

import guard
import release
from guard import decide
from release import Release

if "MISSED" not in inspect.getsource(decide):
    pytest.skip("the challenge is not solved yet", allow_module_level=True)


def numbers(tickets, wrong=0, missed=0):
    return Counter(tickets=tickets, wrong=wrong, missed=missed)


@pytest.mark.parametrize("stable, candidate, what", [
    (numbers(500, 25), numbers(60, 3), "fine"),
    (numbers(500, 25), numbers(60, 5), "fine"),        # 8% and 5%: too close to act
    (numbers(500, 25), numbers(60, 10), "rollback"),
    (numbers(500, 25), numbers(49, 40), "wait"),       # a share of so few tickets says nothing
    (numbers(10, 0), numbers(60, 10), "wait"),         # nothing to compare with
    (numbers(500, 25), numbers(5, 2, missed=2), "rollback"),  # harm does not wait for statistics
    (numbers(500, 25), numbers(5, 1, missed=1), "wait"),
    (Counter(), Counter(), "wait"),
])
def test_decide(stable, candidate, what):
    assert decide(stable, candidate)[0] == what


def counts(**versions):
    return lambda: {(version, False): value for version, value in versions.items()}


def test_a_bad_candidate_goes(released, monkeypatch, capsys):
    released(candidate="v2", percent=50)
    monkeypatch.setattr(guard.feedback, "counts", counts(v1=numbers(500, 25), v2=numbers(60, 20)))
    guard.main()
    assert release.read() == Release() and "rollback" in capsys.readouterr().out


def test_a_good_one_stays_and_is_not_promoted(released, monkeypatch):
    released(candidate="v2", percent=50)
    monkeypatch.setattr(guard.feedback, "counts", counts(v1=numbers(500, 25), v2=numbers(60, 1)))
    guard.main()
    assert release.read() == Release(candidate="v2", percent=50)


def test_a_shadow_is_left_alone(released, capsys):
    released(candidate="v2", shadow=True)
    guard.main()
    assert release.read().shadow and "nothing to guard" in capsys.readouterr().out
