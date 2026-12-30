"""Let only a few calls to Claude run at the same time. The rest waits briefly, then hears "busy"."""
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class Full(Exception):
    """All slots stayed taken. The caller should try again later."""


class Slots:
    def __init__(self, size: int, wait_seconds: float):
        self._free = asyncio.Semaphore(size)
        self._wait = wait_seconds

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        try:
            async with asyncio.timeout(self._wait):
                await self._free.acquire()
        except TimeoutError as e:
            raise Full from e
        try:
            yield
        finally:  # also when the reader goes away in the middle of a stream
            self._free.release()
