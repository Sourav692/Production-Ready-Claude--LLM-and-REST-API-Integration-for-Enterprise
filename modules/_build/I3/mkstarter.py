"""Make code/starter from code/solution. Run it after every change to the solution."""
import shutil
from pathlib import Path

CODE = Path(__file__).resolve().parent / "code"
SOL, OUT = CODE / "solution", CODE / "starter"


def edit(name, *changes):
    """Each change is (start, end, new): replace from start up to, not including, end."""
    s = (SOL / name).read_text()
    for start, end, new in changes:
        assert s.count(start) == 1, (name, start, s.count(start))
        i = s.index(start)
        s = s[:i] + new + s[s.index(end, i + 1):]
    (OUT / name).write_text(s)


OUT.mkdir(exist_ok=True)
EDITED = {"app.py", "reliability.py"}
for path in SOL.glob("*.py"):
    if path.name not in EDITED | {"retry_budget.py"}:
        shutil.copy(path, OUT)
edit("reliability.py",
     ("        self.slots = asyncio.Semaphore(running)", "# [/gate]", '''        # TODO step 2: keep an asyncio.Semaphore for the places at work, and the number of all places.
        self.inside = 0  # at work or waiting

    async def __aenter__(self) -> None:
        # Raise Full if all places are taken. Otherwise count this request, and wait for the semaphore.
        # If waiting ends with an exception, also CancelledError, this request must not be counted any more.
        pass

    async def __aexit__(self, *_) -> None:
        # Give the place back.
        pass
'''),
     ("        if self.used >= self.calls:", "\n\n# Each request to our app", '''        # TODO step 4: raise OverAllowance instead of allowing one call too many.
        self.used += 1
'''),
     ("    take_one()\n    response = await call_next(request)", "# [/middleware]", '''    # TODO step 4: take_one() before the call. After it, read the header retry-after. If it is a number above
    # MOST_WAIT, set the header x-should-retry of the response to "false". It may also hold a date.
    return await call_next(request)
'''),
     ("    match e:\n", "# [/which]", '''    # TODO step 5: "spend" for the two spend limit errors of the SDK, "ramp", "schemas" (that class is in
    # anthropic.types). Otherwise the names of the limits whose header
    # anthropic-ratelimit-<requests, input-tokens or output-tokens>-remaining is "0". Otherwise "unknown".
    return "unknown"
'''))
edit("app.py",
     ("        async with asyncio.timeout(REQUEST_SECONDS), app.state.gate:", '    finally:\n        log.info("resolvedesk calls', '''        # TODO step 3: one deadline of REQUEST_SECONDS around everything, and inside it the gate (app.state.gate).
        yield
'''),
     ("    async with AsyncExitStack() as stack:", "\n\nasync def until", '''    # TODO step 3: enter the gate and start the stream before the deadline (asyncio.timeout_at). The place at the
    # gate is needed until the stream has ended. AsyncExitStack keeps both open after the timeout block is left.
    async with stream_claude(request.app.state.claude, messages, system=REPLY, effort="low") as stream:
        yield Reply(stream, deadline)
'''),
     ("    while True:\n        async with asyncio.timeout_at", '\n\n@app.post("/v1/reply/stream"', '''    # TODO step 3: get each piece with anext() inside asyncio.timeout_at(deadline), and yield it outside.
    async for piece in pieces:
        yield piece
'''))
