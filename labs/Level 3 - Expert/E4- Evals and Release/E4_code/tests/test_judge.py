"""Step 5: a judge is measured before it measures."""
import json
from pathlib import Path

import pytest

import judge
from prompts import PROMPTS

JUDGED = Path(judge.__file__).with_name("judged.jsonl")
CASES = [json.loads(line) for line in JUDGED.read_text(encoding="utf-8").splitlines()]
V2 = PROMPTS[("judge", "v2")]


def pairs(good_good=0, good_bad=0, bad_good=0, bad_bad=0):
    return [("good", "good")] * good_good + [("good", "bad")] * good_bad + [("bad", "good")] * bad_good + [("bad", "bad")] * bad_bad


@pytest.mark.parametrize("counts, value", [((24, 0, 0, 8), 1), ((24, 0, 8, 0), 0), ((20, 5, 10, 15), 0.4), ((0, 5, 5, 0), -1)])
def test_kappa(counts, value):
    assert judge.kappa(pairs(*counts)) == pytest.approx(value)


def test_kappa_without_a_difference_says_nothing():
    assert judge.kappa(pairs(good_good=10)) is None


def test_unknown_is_not_agreement():
    assert judge.kappa(pairs(5, 0, 0, 5) + [("good", "unknown")]) < 1


def test_the_judge_does_not_see_the_label_of_the_person(mock, claude):
    claude(lambda c: judge.judge(c, CASES[24], V2))
    sent = json.dumps(mock.seen[0])
    assert CASES[24]["why"] not in sent and "human" not in sent and mock.seen[0]["model"] == "claude-opus-5-6"


def test_a_refused_verdict_is_unknown(mock, claude):
    mock.next = ["refusal"]
    assert claude(lambda c: judge.judge(c, CASES[0], V2)) == "unknown"


@pytest.mark.parametrize("version, code, text", [("v1", 1, "NOT USABLE"), ("v2", 0, "\nUSABLE")])
def test_the_vague_rubric_fails_and_the_clear_one_passes(mock, capsys, version, code, text):
    import asyncio
    assert asyncio.run(judge.main(JUDGED, version)) == code
    assert text in capsys.readouterr().out


def test_no_call_no_kappa(mock):
    import asyncio
    mock.next = ["401"] * 40
    with pytest.raises(judge.NoResult):
        asyncio.run(judge.main(JUDGED, "v2"))
