"""Step 4: noise, comparison and the gate. The numbers of the mock are invented, but they are the same each time."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import evals
from prompts import PROMPTS

HERE = Path(evals.__file__).parent
GOLDEN = HERE / "golden.jsonl"


def answer(id, right=True, language="en", category="billing", person=False, **got):
    case = {"id": id, "language": language, "category": category, "priority": 2, "needs_human": person, "text": "x"}
    labels = {"category": category if right else "wrong", "priority": 2, "needs_human": person} | got
    return evals.Answer(case, labels, 0.1)


@pytest.mark.parametrize("right, n, low, high", [(45, 50, 0.786, 0.957), (47, 50, 0.838, 0.979), (460, 500, 0.893, 0.941)])
def test_interval(right, n, low, high):
    assert evals.interval(right / n, n) == pytest.approx((low, high), abs=0.001)


def test_the_interval_stays_between_0_and_1():
    low, high = evals.interval(1.0, 12)
    assert low == pytest.approx(0.757, abs=0.001) and high <= 1.0


@pytest.mark.parametrize("better, worse, share", [(3, 1, 0.625), (6, 0, 0.031), (1, 6, 0.125), (6, 4, 0.754), (2, 2, 1), (0, 0, 1)])
def test_luck(better, worse, share):
    assert evals.luck(better, worse) == pytest.approx(share, abs=0.001)


def test_compare_names_the_tickets():
    old = [answer("a", right=False), answer("b"), answer("c")]
    new = [answer("a"), answer("b", right=False), answer("c")]
    assert evals.compare(old, new) == (["a"], ["b"])


def test_several_runs_count_as_one_ticket():
    old = [answer("a"), answer("a", right=False), answer("b")]
    new = [answer("a"), answer("a"), answer("b")]
    assert evals.compare(old, new) == (["a"], [])


def test_a_good_result_passes():
    assert evals.gate([answer(i, person=i < 5) for i in range(40)]) == []


def test_a_bad_language_blocks_a_good_average():
    answers = [answer(i) for i in range(100)] + [answer(200 + i, right=i > 3, language="bn") for i in range(12)]
    assert evals.score(answers, "category") > 0.95
    assert evals.gate(answers) == ["category in language=bn 67%, minimum 80%"]


def test_a_bad_category_blocks():
    answers = [answer(i) for i in range(100)] + [answer(200 + i, right=i > 3, category="other") for i in range(12)]
    assert len(evals.gate(answers)) == 1 and "category=other" in evals.gate(answers)[0]


def test_a_tiny_slice_decides_nothing_even_with_many_runs():
    answers = [answer(i) for i in range(100)] + [answer("bn-1", right=False, language="bn") for _ in range(10)]
    assert evals.gate(answers) == []


def test_missed_people_block():
    answers = [answer(i) for i in range(100)] + [answer(200 + i, person=True, needs_human=i > 2) for i in range(10)]
    assert evals.score(answers, "needs_human") > 0.95
    assert [p for p in evals.gate(answers) if "70%" in p and "person" in p]


def test_the_golden_set_has_no_leaks_and_is_large_enough():
    cases = evals.read(GOLDEN, list(PROMPTS.values()))
    assert len(cases) == 60 and sum(case["source"] == "mistake" for case in cases) >= 10
    assert all(sum(case["language"] == name for case in cases) >= evals.SMALLEST for name in ("en", "hi", "bn", "hinglish"))


def test_an_example_from_the_prompt_is_found():
    cases = [{"id": 1, "text": "My parcel never came, and nobody answers me."}, {"id": 2, "text": "Where is my invoice for the lamp?"}]
    assert evals.leaks(cases, "For example: my parcel never came, and nobody answers me. -> other") == [1]
    assert evals.leaks(cases, 'Example: "my parcel never came and nobody" ...') == [1]  # quotes and commas do not hide it
    assert evals.leaks(cases, "my parcel never came and") == []  # five words in a row can be chance


def test_a_short_ticket_leaks_only_as_a_whole():
    cases = [{"id": 1, "text": "Where is it?"}]
    assert evals.leaks(cases, "x where is it? y") == [1] and evals.leaks(cases, "nowhere is it? y") == []


def test_read_refuses_a_leak_and_a_double_id(tmp_path):
    path = tmp_path / "golden.jsonl"
    line = json.dumps({"id": 1, "text": PROMPTS[("triage", "v1")].text.splitlines()[0]})
    path.write_text(line, encoding="utf-8")
    with pytest.raises(evals.NoResult, match="in a prompt"):
        evals.read(path, list(PROMPTS.values()))
    path.write_text(line + "\n" + line, encoding="utf-8")
    with pytest.raises(evals.NoResult, match="same id"):
        evals.read(path, [])


def run(tmp_path, *args, **environment):
    import os
    env = {name: value for name, value in os.environ.items() if name != "RUN_LIVE"} | environment
    env |= {"PASSED_FILE": str(tmp_path / "passed.json"), "RELEASE_FILE": str(tmp_path / "release.json")}
    done = subprocess.run([sys.executable, str(HERE / "evals.py"), str(GOLDEN), *args], env=env, cwd=tmp_path,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    return done.returncode, done.stdout + done.stderr


def test_ci_blocks_v1_and_v3_and_lets_v2_pass(tmp_path):
    code, text = run(tmp_path, "--version", "v1")
    assert code == 1 and "language=bn 67%" in text and not (tmp_path / "passed.json").exists()
    assert run(tmp_path, "--version", "v3")[0] == 1
    code, text = run(tmp_path, "--version", "v2", "--against", "v1")
    assert code == 0 and "PASSED" in text and "worse: ['en-20', 'en-21']" in text
    assert list(json.loads((tmp_path / "passed.json").read_text())) == [PROMPTS[("triage", "v2")].fingerprint]


def test_ci_no_result_is_exit_code_2(tmp_path):
    code, text = run(tmp_path, RUN_LIVE="1", ANTHROPIC_BASE_URL="http://127.0.0.1:9")
    assert code == 2 and "NO RESULT" in text and "PASSED" not in text
