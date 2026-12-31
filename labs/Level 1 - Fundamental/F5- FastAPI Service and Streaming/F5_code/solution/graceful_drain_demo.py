"""Pure asyncio lifecycle simulation; not a signal handler or ASGI server."""
import asyncio
from contextlib import asynccontextmanager

class Draining(Exception):
    pass

class DrainGate:
    def __init__(self):
        self.ready=True
        self.active=0
        self.empty=asyncio.Event()
        self.empty.set()

    @asynccontextmanager
    async def admitted(self):
        if not self.ready:
            raise Draining("service is draining")
        self.active+=1
        self.empty.clear()
        try:
            yield
        finally:
            self.active-=1
            if self.active==0:
                self.empty.set()

    async def drain(self, grace):
        self.ready=False
        if self.active==0:
            return True
        try:
            async with asyncio.timeout(grace):
                await self.empty.wait()
            return True
        except TimeoutError:
            return False  # caller must handle unfinished tasks

async def main():
    gate=DrainGate()
    entered,release=asyncio.Event(),asyncio.Event()
    async def stream():
        async with gate.admitted():
            entered.set()
            await release.wait()
    task=asyncio.create_task(stream())
    await entered.wait()
    assert not await gate.drain(0.01)
    try:
        async with gate.admitted():
            raise AssertionError("new work admitted")
    except Draining:
        pass
    release.set()
    await task
    assert await gate.drain(1) and gate.active==0
    print("Draining passed: new work blocked, grace bounded, existing work finished")

if __name__=="__main__":
    asyncio.run(main())
