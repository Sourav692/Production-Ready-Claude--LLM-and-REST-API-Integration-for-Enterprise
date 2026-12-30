"""Ask for 20 replies at once. Compare the wait for the first words with the wait for the whole reply."""
import asyncio
import json
import os
import sys
import time

import httpx2

from stream_client import URL

HEADERS = {"Authorization": f"Bearer {os.environ['RESOLVEDESK_KEY']}"}


async def one(http: httpx2.AsyncClient) -> tuple[float | None, float, str]:
    """Seconds to the first words, seconds to the end, and how it ended."""
    start, first, end = time.monotonic(), None, "no done"
    try:
        async with http.stream("POST", f"{URL}/v1/reply/stream", json={"text": "Charged twice."}) as response:
            if response.status_code != 200:
                return None, time.monotonic() - start, str(response.status_code)
            async for line in response.aiter_lines():
                if line.startswith("data:"):
                    kind = json.loads(line[5:])["type"]
                    first = first or time.monotonic() - start
                    end = kind if kind != "delta" else end
    except httpx2.TransportError as e:
        end = type(e).__name__
    return first, time.monotonic() - start, end


def middle_and_worst(values: list[float]) -> str:
    values = sorted(values)
    return f"middle {values[len(values) // 2]:.2f} s, worst {values[-1]:.2f} s" if values else "none"


async def main(count: int) -> None:
    async with httpx2.AsyncClient(headers=HEADERS, timeout=60, limits=httpx2.Limits(max_connections=count)) as http:
        results = await asyncio.gather(*(one(http) for _ in range(count)))
    ends = [end for _, _, end in results]
    print(f"{count} at once: " + ", ".join(f"{ends.count(end)} {end}" for end in sorted(set(ends))))
    good = [(first, total) for first, total, end in results if end == "done"]
    print("first words:", middle_and_worst([first for first, _ in good]))
    print("whole reply:", middle_and_worst([total for _, total in good]))


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 20))
