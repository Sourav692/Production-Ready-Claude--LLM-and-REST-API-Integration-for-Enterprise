"""Does the judge agree with people? Ask that before you believe one of its scores.

python judge.py judged.jsonl                  the clear rubric, judge@v2
python judge.py judged.jsonl --version v1     the vague one"""
import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

import httpx
from anthropic import AsyncAnthropic

import gateway
import spend
from evals import NoResult, claude
from first_call import ClaudeStopped, log
from prompts import PROMPTS, Prompt
from repair import RepairFailed, structured
from tenants import Tenant

ENOUGH = 0.60  # below this kappa, the judge decides nothing


# [judge]
async def judge(client, case: dict, prompt: Prompt) -> str:
    """good, bad or unknown. The label of the person is not sent."""
    shown = {name: case[name] for name in ("ticket", "facts", "reply")}
    try:
        result = await structured(client, prompt.text, json.dumps(shown, ensure_ascii=False), prompt.output, lambda _: [],
                                  prompt="judge", release=f"{prompt.label} {prompt.fingerprint}",
                                  model=prompt.model, effort=prompt.effort)
    except (ClaudeStopped, RepairFailed):
        return "unknown"
    return result.verdict
# [/judge]


# [kappa]
def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Agreement beyond chance. 1: always the same. 0: no better than guessing. None: there is nothing to tell apart."""
    n = len(pairs)
    same = sum(person == judge for person, judge in pairs) / n
    # TODO step 5: chance is the agreement of two people who only guess, with the same number of "good" and "bad".
    # For each label: share of the person times share of the judge. The sum of that is chance.
    # Return (same - chance) / (1 - chance), or None if chance is 1
    return same
# [/kappa]


async def main(path: Path, version: str) -> int:
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    prompt, slots = PROMPTS[("judge", version)], asyncio.Semaphore(5)
    async with (AsyncAnthropic(timeout=60, max_retries=4) as client, httpx.AsyncClient() as local):
        with spend.connect(":memory:") as db:
            gate = gateway.Gateway(client, local, db, Tenant("eval", frozenset({"claude"}), 2.00),
                                   route=(prompt.model,), also=())

            async def one(case):
                async with slots:
                    return await judge(gate, case, prompt)
            try:
                verdicts = await asyncio.gather(*map(one, cases))
            except gateway.FAILURES as e:
                raise NoResult(f"a call failed: {gateway.why(e)}") from e
    pairs = [(case["human"], verdict) for case, verdict in zip(cases, verdicts)]
    bad = [verdict for person, verdict in pairs if person == "bad"]
    value = kappa(pairs)
    print(f"{prompt.label}, {len(cases)} replies, a person calls {len(bad)} of them bad")
    print(f"same verdict: {sum(a == b for a, b in pairs) / len(pairs):.0%}   kappa {'none' if value is None else f'{value:.2f}'}")
    print(f"bad replies found: {bad.count('bad')} of {len(bad)}   unknown: {verdicts.count('unknown')}")
    for case, (person, verdict) in zip(cases, pairs):
        if person != verdict:
            print(f"  {case['id']}: person {person}, judge {verdict}   ({case['why']})")
    usable = value is not None and value >= ENOUGH
    print(f"\n{'USABLE' if usable else 'NOT USABLE'}, minimum {ENOUGH:.2f}")
    return int(not usable)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.ERROR)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path)
    parser.add_argument("--version", default="v2", choices=[v for name, v in PROMPTS if name == "judge"])
    args = parser.parse_args()
    try:
        with claude() as url:
            if url:
                os.environ["ANTHROPIC_BASE_URL"] = url
                print("MOCK: these numbers are invented and say nothing about the real Claude\n")
            sys.exit(asyncio.run(main(args.path, args.version)))
    except NoResult as e:
        print(f"\nNO RESULT: {e}")
        sys.exit(2)
