"""Pure asyncio overload lab. One event loop; no live model traffic."""
import asyncio

class Overloaded(Exception):
    pass

class Gate:
    def __init__(self, concurrency=2, waiting=1):
        self.slots = asyncio.Semaphore(concurrency)
        self.capacity = concurrency + waiting
        self.admitted = 0

    async def run(self, operation, deadline):
        loop = asyncio.get_running_loop()
        if deadline <= loop.time():
            raise TimeoutError("expired before admission")
        # No await between check and increment: same event loop.
        if self.admitted >= self.capacity:
            raise Overloaded("no waiting capacity")
        self.admitted += 1
        try:
            async with asyncio.timeout_at(deadline):
                async with self.slots:
                    if deadline <= loop.time():
                        raise TimeoutError("expired before dispatch")
                    return await operation()
        finally:
            self.admitted -= 1

async def main():
    gate, release = Gate(), asyncio.Event()
    started = []
    loop = asyncio.get_running_loop()
    async def work(name):
        started.append(name)
        await release.wait()
        return name

    a = asyncio.create_task(gate.run(lambda: work("a"), loop.time() + 5))
    b = asyncio.create_task(gate.run(lambda: work("b"), loop.time() + 5))
    await asyncio.sleep(0)
    c = asyncio.create_task(gate.run(lambda: work("c"), loop.time() + 0.05))
    await asyncio.sleep(0)
    try:
        await gate.run(lambda: work("d"), loop.time() + 5)
    except Overloaded:
        pass
    else:
        raise AssertionError("unbounded admission")
    try:
        await c
    except TimeoutError:
        pass
    else:
        raise AssertionError("queued work should time out")
    assert started == ["a", "b"]
    release.set()
    assert await asyncio.gather(a, b) == ["a", "b"]
    assert gate.admitted == 0
    assert await gate.run(lambda: work("e"), loop.time() + 1) == "e"
    print("Backpressure passed: full queue, expired work and released permits")

if __name__ == "__main__":
    asyncio.run(main())
