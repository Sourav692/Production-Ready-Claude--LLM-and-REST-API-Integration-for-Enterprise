"""Halve the receipts until the answers fail: python shrink.py

Prints right, unreadable and wrong fields for each size. 40 calls: free on the mock, billed on the real API."""
import asyncio
import json
from pathlib import Path

from anthropic import AsyncAnthropic

from first_call import MODEL, price
from media import media_block
from receipt import UNREADABLE, read_receipt
from repair import STATS

FOLDER = Path("receipts")
EDGES = (1600, 800, 400, 200)


async def main() -> None:
    truth = json.loads((FOLDER / "truth.json").read_text())
    print("long side   right   unreadable   wrong   dollars per receipt")
    async with AsyncAnthropic(timeout=60, max_retries=2) as client:
        for edge in EDGES:
            tally, before = {"right": 0, UNREADABLE: 0, "wrong": 0}, STATS["dollars"]
            for name, printed in truth.items():
                receipt = await read_receipt(client, media_block(FOLDER / name, edge))
                for field, value in receipt:
                    same = value.replace(",", "") == printed[field].replace(",", "")
                    tally["right" if same else UNREADABLE if value == UNREADABLE else "wrong"] += 1
            dollars = (STATS["dollars"] - before) / len(truth)
            print(f"{edge:>9}{tally['right']:>8}{tally[UNREADABLE]:>13}{tally['wrong']:>8}{dollars:>22.5f}")


if __name__ == "__main__":
    asyncio.run(main())
