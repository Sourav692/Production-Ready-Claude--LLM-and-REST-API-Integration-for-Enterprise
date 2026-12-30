"""What does the cache save? Asks all questions in questions.txt and adds up the bill. This file is complete.

python cache_lab.py --cache none       every question pays for the whole policy
python cache_lab.py                    the way of policy.py
python cache_lab.py --clock            the current time at the start of the system prompt
python cache_lab.py --at-once          all questions at the same moment
python cache_lab.py --pause 6          six seconds between two questions"""
import argparse
import asyncio
import logging
import sys
from datetime import date, datetime
from pathlib import Path

import anthropic
from anthropic import AsyncAnthropic
from anthropic.types import Message

from first_call import MODEL, ClaudeStopped, all_input, call_claude_async, cost, explain, log, price
from policy import SYSTEM, first_alone, question

QUESTIONS = Path(__file__).with_name("questions.txt")


async def ask_all(client: AsyncAnthropic, texts: list[str], args: argparse.Namespace) -> list[Message]:
    def call(text: str):
        async def go() -> Message:
            system = f"Current time: {datetime.now().isoformat()}\n\n{SYSTEM}" if args.clock else SYSTEM
            msg = await call_claude_async(client, question(text, date.today()), system=system,
                                          cache=None if args.cache == "none" else args.cache)
            await asyncio.sleep(args.pause)
            return msg
        return go

    calls = [call(text) for text in texts]
    if args.at_once:
        return await asyncio.gather(*(go() for go in calls))
    results = await first_alone(calls, at_once=1 if args.pause else 5)
    for result in results:
        if isinstance(result, BaseException):
            raise result
    return results


def report(answers: list[Message]) -> None:
    print("call   full price   written   read      input cost")
    paid = without = 0.0
    for n, msg in enumerate(answers, 1):
        usage = msg.usage
        dollars = cost(MODEL, usage) - price(MODEL, 0, usage.output_tokens)
        paid, without = paid + dollars, without + price(MODEL, all_input(usage), 0)
        if n <= 3 or n == len(answers):
            print(f"{n:>4}{usage.input_tokens:>13}{usage.cache_creation_input_tokens:>10}"
                  f"{usage.cache_read_input_tokens:>7}{f'${dollars:.6f}':>16}")
        elif n == 4:
            print(" ...")
    read = sum(msg.usage.cache_read_input_tokens for msg in answers) / sum(all_input(msg.usage) for msg in answers)
    wrote = sum(msg.usage.cache_creation_input_tokens > 0 for msg in answers)
    change = round(paid / without - 1, 2) + 0.0  # no minus sign in front of a zero
    print(f"{len(answers)} calls, {wrote} wrote to the cache: input ${paid:.4f}, without a cache ${without:.4f} ({change:+.0%}). "
          f"{read:.0%} of the input was read from the cache.")


async def main(args: argparse.Namespace) -> None:
    texts = [line for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line][:args.calls]
    async with AsyncAnthropic(timeout=60, max_retries=2) as client:
        report(await ask_all(client, texts, args))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", default="system", choices=["none", "system", "conversation"])
    parser.add_argument("--clock", action="store_true")
    parser.add_argument("--at-once", action="store_true")
    parser.add_argument("--pause", type=float, default=0)
    parser.add_argument("--calls", type=int, default=20)
    parser.add_argument("--log", metavar="FILE", help="write the log lines into this file")
    args = parser.parse_args()
    logging.basicConfig(format="%(message)s", filename=args.log, encoding="utf-8")
    log.setLevel(logging.INFO if args.log else logging.ERROR)
    try:
        asyncio.run(main(args))
    except (ClaudeStopped, anthropic.APIError) as e:
        sys.exit(explain(e))
