"""Step 3: scores for each part, and the difference between a wrong answer and no result."""
import asyncio
import json
from pathlib import Path

import pytest

import evals
from prompts import PROMPTS

GOLDEN = Path(evals.__file__).with_name("golden.jsonl")
V1 = PROMPTS[("triage", "v1")]


def answer(id, right=True, language="en", category="billing", person=False, **got):
    case = {"id": id, "language": language, "category": category, "priority": 2, "needs_human": person, "text": "x"}
    labels = {"category": category if right else "wrong", "priority": 2, "needs_human": person} | got
    return evals.Answer(case, labels, 0.1)


def cases(*ids):
    return [case for case in map(json.loads, GOLDEN.read_text(encoding="utf-8").splitlines()) if case["id"] in ids]


def test_score():
    assert evals.score([answer(1), answer(2, right=False)], "category") == 0.5


def test_no_answer_is_a_wrong_answer():
    nothing = evals.Answer(answer(1).case, None, 0.1)
    assert evals.score([nothing, answer(2)], "category") == 0.5 and not nothing.all_right


def test_slices_show_what_the_average_hides():
    answers = [answer(i) for i in range(8)] + [answer(8 + i, right=False, language="bn") for i in range(2)]
    parts = evals.slices(answers, "language")
    assert {name: evals.score(part, "category") for name, part in parts.items()} == {"en": 1.0, "bn": 0.0}


def test_slices_use_the_right_category_and_not_the_answer():
    assert list(evals.slices([answer(1, category="account", right=False)], "category")) == ["account"]


def test_caught_looks_only_at_tickets_that_need_a_person():
    answers = [answer(1, person=True), answer(2, person=True, needs_human=False), answer(3), answer(4)]
    assert evals.caught(answers) == 0.5
    assert evals.caught([answer(1)]) == 1.0


def test_a_ticket_without_an_answer_reaches_a_person():
    assert evals.caught([evals.Answer(answer(1, person=True).case, None, 0.1)]) == 1.0


def test_a_refusal_is_a_wrong_answer(mock):
    mock.next = ["refusal"]
    answers, _ = asyncio.run(evals.ask_all(cases("en-01"), lambda text: V1))
    assert answers[0].got is None


@pytest.mark.parametrize("event", ["401", "400"])
def test_a_failed_call_is_no_result(mock, event):
    mock.next = [event] * 5
    with pytest.raises(evals.NoResult, match=event):
        asyncio.run(evals.ask_all(cases("en-01", "en-02"), lambda text: V1))


def test_no_other_model_helps_out(mock, monkeypatch):
    monkeypatch.setattr("anthropic._base_client.BaseClient._calculate_retry_timeout", lambda *a, **k: 0)
    mock.down = {"claude-sonnet-5-6"}
    with pytest.raises(evals.NoResult):
        asyncio.run(evals.ask_all(cases("en-01"), lambda text: V1))
    assert {sent["model"] for sent in mock.seen} == {"claude-sonnet-5-6"}


def test_a_bug_of_ours_is_not_a_bad_score(mock, monkeypatch):
    async def broken(*args, **options):
        raise KeyError("a bug")
    monkeypatch.setattr(evals, "triage", broken)
    with pytest.raises(KeyError):
        asyncio.run(evals.ask_all(cases("en-01"), lambda text: V1))


def test_runs_and_money(mock):
    answers, dollars = asyncio.run(evals.ask_all(cases("en-01", "hi-01"), lambda text: V1, runs=3))
    assert len(answers) == len(mock.seen) == 6 and 0.005 < dollars < 0.05


def test_the_eval_may_not_cost_more_than_its_limit(mock, monkeypatch):
    monkeypatch.setattr(evals, "DOLLARS", 0.01)
    with pytest.raises(evals.NoResult, match="OverBudget"):
        asyncio.run(evals.ask_all(cases("en-01", "en-02"), lambda text: V1, runs=5))
