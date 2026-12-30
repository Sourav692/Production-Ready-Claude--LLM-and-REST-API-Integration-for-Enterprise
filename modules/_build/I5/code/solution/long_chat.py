"""A chat with 30 questions. Does Claude still know the order from the first one? This file is complete.

python long_chat.py                    no limit: the prompt grows with every turn
python long_chat.py --limit 5000       a summary takes the place of the history
python long_chat.py --keep-last 5      only the last five messages: do not do this"""
import argparse
import asyncio
import logging
import sys

import anthropic
from anthropic import AsyncAnthropic

from context_budget import LongChat, TooLong
from first_call import MODEL, ClaudeStopped, explain, log, price
from policy import SYSTEM

FIRST = "A customer writes about order ord_0001. It was charged twice. What do we do first?"
MORE = ["How long does a refund to a card take?", "And to UPI?", "What if the card has expired?",
        "May I approve INR 900 myself?", "And INR 1,400?", "The customer is angry. What do I write?"]
LAST = "Which order did I ask about at the beginning?"


class Costs(logging.Handler):
    """Reads our own log lines, so that this script shows what the log shows."""

    def __init__(self):
        super().__init__()
        self.sizes, self.dollars, self.without, self.notes = [], 0.0, 0.0, []

    def emit(self, record: logging.LogRecord) -> None:
        line = record.getMessage()
        if line.startswith("claude request_id"):
            values = dict(part.split("=", 1) for part in line.split() if "=" in part)
            self.sizes.append((int(values["in"]), int(values["cached"])))
            self.dollars += float(values["cost"].removeprefix("$"))
            self.without += price(MODEL, int(values["in"]), int(values["out"]))
        elif line.startswith("context"):
            self.notes.append(line)


async def main(args: argparse.Namespace) -> None:
    costs = Costs()
    log.addHandler(costs)
    async with AsyncAnthropic(timeout=60, max_retries=2) as client:
        chat = LongChat(client, SYSTEM, args.limit)
        for turn in range(1, args.turns + 1):
            text = FIRST if turn == 1 else LAST if turn == args.turns else MORE[turn % len(MORE)]
            answer = await chat.send(text)
            for note in costs.notes:
                print(f"        {note}")
            costs.notes.clear()
            if turn in (1, 2, 3) or turn % 5 == 0:
                print(f"turn {turn:>2}: {costs.sizes[-1][0]:>5} tokens sent, {costs.sizes[-1][1]:>5} of them read from the cache")
            if args.keep_last:
                chat.messages = chat.messages[-args.keep_last + 1:]
    print(f"You:    {LAST}\nClaude: {answer}")
    print(f"{sum(size for size, _ in costs.sizes):,} input tokens in {len(costs.sizes)} requests, "
          f"${costs.dollars:.4f}. Without a cache: ${costs.without:.4f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=500_000)
    parser.add_argument("--turns", type=int, default=30)
    parser.add_argument("--keep-last", type=int, default=0)
    args = parser.parse_args()
    log.setLevel(logging.INFO)
    log.propagate = False
    try:
        asyncio.run(main(args))
    except TooLong as e:
        sys.exit(f"Too long: {e}")
    except anthropic.BadRequestError as e:
        sys.exit(f"400: {e.body['error']['message']}")
    except (ClaudeStopped, anthropic.APIError) as e:
        sys.exit(explain(e))
