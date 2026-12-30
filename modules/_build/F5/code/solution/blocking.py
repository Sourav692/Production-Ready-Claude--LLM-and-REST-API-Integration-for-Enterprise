"""Three calls to Claude at once, with the async client and with the wrong one.

Plan slow answers first:  python mock_claude.py next slow slow slow slow slow slow"""
import asyncio
import time

from anthropic import Anthropic, AsyncAnthropic
from dotenv import load_dotenv

load_dotenv()

REQUEST = {"model": "claude-sonnet-5-6", "max_tokens": 1000, "messages": [{"role": "user", "content": "Hello"}]}


async def right(client: AsyncAnthropic) -> None:
    await client.messages.create(**REQUEST)


async def wrong(client: Anthropic) -> None:
    client.messages.create(**REQUEST)  # no await: nothing else can run until the answer is here


async def heartbeat(gaps: list[float]) -> None:
    """Stands for all other work, such as a health check. It wants to run every 0.05 seconds."""
    while True:
        start = time.monotonic()
        await asyncio.sleep(0.05)
        gaps.append(time.monotonic() - start)


async def measure(name: str, call, client) -> None:
    gaps: list[float] = []
    beat = asyncio.create_task(heartbeat(gaps))
    await asyncio.sleep(0.1)
    start = time.monotonic()
    await asyncio.gather(*(call(client) for _ in range(3)))
    seconds = time.monotonic() - start
    await asyncio.sleep(0.1)
    beat.cancel()
    print(f"{name:<14} three answers after {seconds:4.1f} s, longest silence of the server {max(gaps):4.1f} s")


async def main() -> None:
    async with AsyncAnthropic() as client:
        await measure("AsyncAnthropic", right, client)
    with Anthropic() as client:
        await measure("Anthropic", wrong, client)


if __name__ == "__main__":
    asyncio.run(main())
