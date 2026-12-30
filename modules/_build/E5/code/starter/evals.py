"""Measure a version of the triage prompt with tickets whose right labels a person has chosen.

python evals.py golden.jsonl                             the version that is stable today
python evals.py golden.jsonl --version v2 --against v1   and compare it with another one
python evals.py golden.jsonl --version v2 --easy v3      v3 for easy tickets, v2 for the rest
python evals.py golden.jsonl --runs 3                    ask each ticket 3 times

Exit code 0: passed. 1: too many wrong answers. 2: no result, for example because the API was down."""
import argparse
import asyncio
import json
import logging
import os
import statistics
import string
import sys
import time
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from math import comb, sqrt
from pathlib import Path

import httpx
from anthropic import AsyncAnthropic

import gateway
import release
import spend
from first_call import log
from lab_server import running
from prompts import PROMPTS, Prompt
from tenants import Tenant
from triage import TriageError, triage

LABELS = ("category", "priority", "needs_human")
# [limits]
THRESHOLDS = {"category": 0.90, "needs_human": 0.95}
SLICE = 0.80  # for the category, in each language and in each category
SMALLEST = 10  # a slice with fewer tickets is shown, but it decides nothing
CAUGHT = 0.90  # of the tickets that need a person
# [/limits]
DOLLARS = 2.00  # one eval may not cost more


class NoResult(Exception):
    """We could not measure. This says nothing about the prompt."""


@dataclass
class Answer:
    case: dict
    got: dict | None  # None: triage ended without labels, so the customer would get none either
    seconds: float

    def right(self, name: str) -> bool:
        return self.got is not None and self.got[name] == self.case[name]

    @property
    def all_right(self) -> bool:
        return all(map(self.right, LABELS))


# [read]
def words(text: str) -> list[str]:
    """Without the marks around them, because an example in a prompt often stands in quotes."""
    return [word for part in text.lower().split() if (word := part.strip(string.punctuation + "।“”"))]


def leaks(cases: list[dict], seen: str) -> list:
    """IDs of the test tickets that share six words in a row, or all their words, with a text that the author has used."""
    seen = f" {' '.join(words(seen))} "
    return [case["id"] for case in cases
            if any(f" {' '.join(part)} " in seen for part in
                   [w[i:i + 6] for w in [words(case["text"])] for i in range(max(1, len(w) - 5))])]


def read(path: Path, prompts: list[Prompt]) -> list[dict]:
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len({case["id"] for case in cases}) < len(cases):
        raise NoResult("two tickets have the same id")
    seen = "\n".join(prompt.text for prompt in prompts)
    if (tickets := path.with_name("tickets.jsonl")).exists():  # the tickets that we look at while we write prompts
        seen += "\n" + tickets.read_text(encoding="utf-8")
    if found := leaks(cases, seen):
        raise NoResult(f"these test tickets are in a prompt or in tickets.jsonl: {found}")
    return cases
# [/read]


# [ask]
async def ask_all(cases: list[dict], pick: Callable[[str], Prompt], runs: int = 1) -> tuple[list[Answer], float]:
    """All answers and the dollars. Each model gets a gateway without a fallback: we want to measure this model."""
    slots = asyncio.Semaphore(5)
    async with (AsyncAnthropic(timeout=60, max_retries=4) as client, httpx.AsyncClient() as local):
        with spend.connect(":memory:") as db:
            tenant = Tenant("eval", frozenset({"claude"}), DOLLARS)

            async def one(case: dict) -> Answer:
                prompt = pick(case["text"])
                async with slots:
                    gate = gateway.Gateway(client, local, db, tenant, route=(prompt.model,), also=())
                    start = time.monotonic()
                    try:
                        got = (await triage(gate, case["text"], prompt)).model_dump(mode="json")
                    except TriageError:
                        got = None  # an answer that nobody can use is a wrong answer
                    return Answer(case, got, time.monotonic() - start)

            try:
                answers = await asyncio.gather(*(one(case) for _ in range(runs) for case in cases))
            except gateway.FAILURES as e:  # nothing else: a bug in our own code should look like a bug
                raise NoResult(f"a call failed: {gateway.why(e)}") from e
            dollars = db.execute("SELECT coalesce(sum(dollars), 0) FROM spend").fetchone()[0]
    return answers, dollars
# [/ask]


# [score]
def score(answers: list[Answer], name: str) -> float:
    return statistics.mean(answer.right(name) for answer in answers)


def slices(answers: list[Answer], by: str) -> dict[str, list[Answer]]:
    """The answers for each language, or for each category that a person has chosen."""
    found = {}
    for answer in answers:
        found.setdefault(answer.case[by], []).append(answer)
    return found


def caught(answers: list[Answer]) -> float:
    """Of the tickets that need a person, how many got one? No answer goes to a person too."""
    urgent = [answer for answer in answers if answer.case["needs_human"]]
    return statistics.mean(answer.got is None or answer.got["needs_human"] for answer in urgent) if urgent else 1.0
# [/score]


# [interval]
def interval(share: float, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson: the true share is probably in here. n is the number of tickets, not of calls."""
    middle, half = share + z * z / (2 * n), z * sqrt(share * (1 - share) / n + z * z / (4 * n * n))
    return (middle - half) / (1 + z * z / n), (middle + half) / (1 + z * z / n)
# [/interval]


# [compare]
def by_ticket(answers: list[Answer]) -> dict:
    """ID -> share of the runs in which all labels were right."""
    found = {}
    for answer in answers:
        found.setdefault(answer.case["id"], []).append(answer.all_right)
    return {i: statistics.mean(rights) for i, rights in found.items()}


def compare(old: list[Answer], new: list[Answer]) -> tuple[list, list]:
    """The tickets that got better, and the ones that got worse."""
    before, after = by_ticket(old), by_ticket(new)
    return [i for i in before if after[i] > before[i]], [i for i in before if after[i] < before[i]]


def luck(better: int, worse: int) -> float:
    """If both versions were equally good, how often would chance give a result at least as uneven? (sign test)"""
    n = better + worse
    return min(1.0, 2 * sum(comb(n, k) for k in range(min(better, worse) + 1)) / 2 ** n)
# [/compare]


# [gate]
def gate(answers: list[Answer]) -> list[str]:
    """The reasons not to release. An empty list means passed."""
    found = [f"{name} {score(answers, name):.0%}, minimum {least:.0%}"
             for name, least in THRESHOLDS.items() if score(answers, name) < least]
    for by in ("language", "category"):
        for name, part in slices(answers, by).items():
            if len(by_ticket(part)) >= SMALLEST and score(part, "category") < SLICE:
                found.append(f"category in {by}={name} {score(part, 'category'):.0%}, minimum {SLICE:.0%}")
    if caught(answers) < CAUGHT:
        found.append(f"only {caught(answers):.0%} of the tickets for a person reached one, minimum {CAUGHT:.0%}")
    return found
# [/gate]


def show(answers: list[Answer], dollars: float) -> None:
    n = len(by_ticket(answers))
    for name in LABELS:
        share = score(answers, name)
        low, high = interval(share, n)
        print(f"{name:<12} {share:6.1%}   probably {low:.0%} to {high:.0%}"
              + (f"   minimum {THRESHOLDS[name]:.0%}" if name in THRESHOLDS else ""))
    print(f"{'person':<12} {caught(answers):6.1%}   of the tickets that need one   minimum {CAUGHT:.0%}")
    for by in ("language", "category"):
        print(f"category by {by}: " + ", ".join(
            f"{name} {score(part, 'category'):.0%} of {len(by_ticket(part))}" for name, part in slices(answers, by).items()))
    right = sum(answer.all_right for answer in answers)
    seconds = sorted(answer.seconds for answer in answers)
    print(f"all labels right: {right} of {len(answers)}   ${dollars:.4f}, ${dollars / max(right, 1):.6f} for each right answer   "
          f"{statistics.median(seconds):.2f} s, slowest 5% over {seconds[int(len(seconds) * 0.95)]:.2f} s")


def picker(version: str, easy: str | None = None) -> Callable[[str], Prompt]:
    chosen = release.Release(stable=version, easy=easy)
    return lambda text: release.choose("eval", text, chosen)


async def main(args: argparse.Namespace) -> int:
    used = [PROMPTS[("triage", version)] for version in (args.version, args.easy, args.against) if version]
    cases = read(args.path, used)
    name = f"triage@{args.version}" + (f" with {args.easy} for easy tickets" if args.easy else "")
    print(f"{name}, {len(cases)} tickets, {args.runs} runs")
    answers, dollars = await ask_all(cases, picker(args.version, args.easy), args.runs)
    show(answers, dollars)
    if args.against:
        print(f"\ncompared with triage@{args.against}")
        old, before = await ask_all(cases, picker(args.against), args.runs)
        show(old, before)
        better, worse = compare(old, answers)
        print(f"better: {better}\nworse: {worse}\nchance alone would do this in {luck(len(better), len(worse)):.0%} of all comparisons")
    problems = gate(answers)
    print("\nPASSED" if not problems else "\nBLOCKED\n" + "\n".join(f"- {problem}" for problem in problems))
    if not problems:
        remember(release.key(args.version, args.easy), args.path, len(cases))
    return int(bool(problems))


def remember(key: str, path: Path, tickets: int) -> None:
    """release.py releases only what is in this file."""
    known = json.loads(release.PASSED.read_text(encoding="utf-8")) if release.PASSED.exists() else {}
    known[key] = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "set": path.name, "tickets": tickets}
    release.PASSED.write_text(json.dumps(known, indent=2) + "\n", encoding="utf-8")


def claude():
    """RUN_LIVE=1 asks the real Claude and costs money. Otherwise the mock runs inside this program."""
    if os.getenv("RUN_LIVE") == "1":
        return nullcontext()
    from mock_claude import app
    os.environ["ANTHROPIC_API_KEY"], app.state.quiet = "not-a-real-key", True
    return running(app)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.ERROR)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path)
    parser.add_argument("--version", default=release.read().stable)
    parser.add_argument("--easy")
    parser.add_argument("--against")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    if wrong := [v for v in (args.version, args.easy, args.against) if v and ("triage", v) not in PROMPTS]:
        parser.error(f"there is no triage@{wrong[0]}")
    try:
        with claude() as url:
            if url:
                os.environ["ANTHROPIC_BASE_URL"] = url
                print("MOCK: these numbers are invented and say nothing about the real Claude\n")
            sys.exit(asyncio.run(main(args)))
    except NoResult as e:
        print(f"\nNO RESULT: {e}")
        sys.exit(2)
