import pytest

from first_call import Refused, Truncated

budget = pytest.importorskip("budget", reason="challenge: starter/budget.py does not exist yet")
QUESTION = "Customer was charged twice."  # 20 input tokens, 142 output tokens on the mock


def limits(mock):
    return [body["max_tokens"] for body in mock.seen]


def test_enough_room_needs_one_call(mock):
    assert budget.ask_within(QUESTION, 1.00).startswith("First check")
    assert limits(mock) == [1024]


def test_cut_off_answer_runs_again_with_double_the_room(mock):
    assert budget.ask_within(QUESTION, 1.00, max_tokens=50).startswith("First check")
    assert limits(mock) == [50, 100, 200]


def test_ceiling_ends_the_reruns(mock):
    with pytest.raises(Truncated):
        budget.ask_within(QUESTION, 1.00, max_tokens=50, ceiling=80)
    assert limits(mock) == [50, 80]


def test_nothing_is_sent_if_the_first_call_could_cost_too_much(mock):
    with pytest.raises(budget.OverBudget):
        budget.ask_within(QUESTION, 0.0005, max_tokens=50)  # worst case: $0.000540
    assert limits(mock) == []


def test_money_already_spent_counts(mock):
    with pytest.raises(budget.OverBudget):
        budget.ask_within(QUESTION, 0.0015, max_tokens=50)  # $0.000540, then up to $0.001040
    assert limits(mock) == [50]


@pytest.mark.parametrize("event, error", [("refusal", Refused), ("model_context_window_exceeded", Truncated)])
def test_more_room_does_not_help_here(mock, event, error):
    mock.next = [event]
    with pytest.raises(error):
        budget.ask_within(QUESTION, 1.00)
    assert len(mock.seen) == 1


def test_unknown_price_stops_the_call(mock, monkeypatch):
    monkeypatch.setattr(budget, "MODEL", "some-new-model")
    with pytest.raises(ValueError):
        budget.ask_within(QUESTION, 1.00)
    assert limits(mock) == []
