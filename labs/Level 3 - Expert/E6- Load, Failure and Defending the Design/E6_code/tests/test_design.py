"""Step 7: the form of the design document."""
from pathlib import Path

import pytest

import check_design

GOOD = "\n".join(f"## {name}\ntext" for name in check_design.SECTIONS).replace(
    "## Architecture\ntext", "## Architecture\n```mermaid\nflowchart LR\n```").replace(
    "## Decisions\ntext", "## Decisions\n" + "Not chosen: x. " * 3).replace(
    "## Numbers\ntext", "## Numbers\n5 for each second").replace(
    "## Failures\ntext", "## Failures\n" + " ".join(f"evidence/{name}.txt" for name in check_design.DRILLS))


def test_a_complete_document():
    assert check_design.problems(GOOD) == []


@pytest.mark.parametrize("old, new, problem", [
    ("## Not tested\ntext", "", "no section: Not tested"), ("## Not tested\ntext", "## Not tested\n", "no section: Not tested"),
    ("```mermaid", "```text", "no diagram in Architecture"), ("Not chosen: x. " * 3, "Not chosen: x. ", '1 times "Not chosen:" in Decisions, at least 3'),
    ("5 for each second", "fast", "no number in Numbers"), ("evidence/crash.txt", "", "no proof for crash"),
    ("## Problem\ntext", "## Problem\nTODO", "there is still a TODO"), ("## Problem\ntext", "## Problem\n" + "word " * 1200, "at most 1100")])
def test_what_is_missing(old, new, problem):
    assert any(problem in line for line in check_design.problems(GOOD.replace(old, new)))


def test_our_design_is_complete():
    path = Path(check_design.__file__).with_name("DESIGN.md")
    if not path.exists():
        pytest.skip("no DESIGN.md yet")
    assert check_design.problems(path.read_text(encoding="utf-8")) == []
