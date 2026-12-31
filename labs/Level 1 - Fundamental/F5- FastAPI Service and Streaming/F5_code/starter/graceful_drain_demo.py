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
        # TODO (Step 10): Reject admissions after readiness is false; increment synchronously, clear empty and release in finally, signalling when zero.
        raise NotImplementedError("Complete the production lab TODO")
        if False:
            yield

    async def drain(self, grace):
        # TODO (Step 10): Set readiness false immediately and wait only within the grace budget; return false on timeout without pretending work finished.
        raise NotImplementedError("Complete the production lab TODO")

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
