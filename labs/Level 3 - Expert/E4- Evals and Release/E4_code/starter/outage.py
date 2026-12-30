"""Triage one ticket after the other and show who answers. Take a model down in another terminal while it runs.

python outage.py 12              twelve tickets
python outage.py 12 --cooldown 3 test a broken model again after 3 seconds, not after 30"""
import argparse
import asyncio
import logging
import time

import gateway
from first_call import call_claude_async, log


async def main(tickets: int, cooldown: float, pause: float) -> None:
    async with gateway.connect() as gate:
        for breaker in gate.breakers.values():
            breaker.cooldown = cooldown
        for number in range(1, tickets + 1):
            start = time.monotonic()
            try:
                msg = await call_claude_async(gate, [{"role": "user", "content": "Was ord_0001 charged twice?"}],
                                              prompt="outage")
                who = msg.model
            except gateway.FAILURES as e:
                who = f"nobody ({gateway.why(e)})"
            print(f"ticket {number:>2}  {time.monotonic() - start:4.1f} s  {who}", flush=True)
            await asyncio.sleep(pause)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tickets", nargs="?", type=int, default=12)
    parser.add_argument("--cooldown", type=float, default=30)
    parser.add_argument("--pause", type=float, default=0.5)
    args = parser.parse_args()
    logging.basicConfig(format="  %(message)s")
    log.setLevel(logging.WARNING)
    asyncio.run(main(args.tickets, args.cooldown, args.pause))
