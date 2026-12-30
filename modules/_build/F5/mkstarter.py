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
for name in ("mock_claude.py", "first_call.py", "triage.py", "repair.py", "blocking.py", "load.py", "ticket.json"):
    shutil.copy(SOL / name, OUT)
edit("app.py",
     ('    app.state.key = os.environ["RES', "# [/lifespan]", '''    # TODO step 3: read RESOLVEDESK_KEY into app.state.key as bytes, and do not start without it.
    # Then keep one AsyncAnthropic client (timeout 60, max_retries 2) in app.state.claude until the app stops.
    yield
'''),
     ("    if isinstance(e, (ClaudeStopped, TriageError)):", "\n\nasync def answer_failure", '''    # TODO step 4: needs_person 502, timeout 504, busy 503, our_fault 500. When may the caller try again?
    return 500, Problem(code="our_fault", retry=False)
'''),
     ("    async with asyncio.timeout(TRIAGE_SECONDS):", "# [/triage]", '''    # TODO step 4: stop after TRIAGE_SECONDS, whatever the SDK is doing.
    return await triage(request.app.state.claude, body.text)
'''),
     ("    try:\n        async for text in stream.text_stream:", "# [/reply]", '''    # TODO step 5: Done only after last_message(stream) has checked the answer.
    # The 200 is gone, so a failure (see FAILURES) has to be an event too.
    async for text in stream.text_stream:
        yield Delta(text=text)
    yield Done()
'''))
edit("stream_client.py",
     ("    try:\n        for line in lines:", "# [/read]", '''    # TODO step 6: return the text only after done. An error event, a lost connection
    # and an end without done all raise Incomplete.
    for line in lines:
        if line.startswith("data:"):
            event = json.loads(line.removeprefix("data:"))
            if event["type"] == "delta":
                parts.append(event["text"])
                show(event["text"])
    return "".join(parts)
'''))
