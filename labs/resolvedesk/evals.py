import asyncio
import json
import sys
from pathlib import Path

from anthropic import AsyncAnthropic

from triage import triage

THRESHOLDS = {"category": 0.90, "needs_human": 0.95}


async def main(path: str) -> int:
    cases = [json.loads(x) for x in Path(path).read_text().splitlines() if x]
    limit = asyncio.Semaphore(5)

    async with AsyncAnthropic() as client:
        async def one(case):
            async with limit:
                try:
                    return await triage(client, case["text"])
                except Exception:
                    return None  # failed calls count as wrong

        outputs = await asyncio.gather(*(one(c) for c in cases))

    failed = False
    for name, minimum in THRESHOLDS.items():
        hits = sum(o is not None and getattr(o, name) == c[name]
                   for o, c in zip(outputs, cases))
        score = hits / len(cases)
        print(f"{name}: {score:.2%} (minimum {minimum:.0%})")
        failed |= score < minimum
    return int(failed)


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1])))
