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
EDITED = {"app.py", "webhook.py", "jobs.py", "worker.py", "ticket_state.py"}
for path in SOL.glob("*.py"):
    if path.name not in EDITED:
        shutil.copy(path, OUT)
edit("webhook.py",
     ("    event_id, timestamp = headers.get(", "# [/verify]", '''    # TODO step 2: read webhook-id, webhook-timestamp and webhook-signature. A missing header means False.
    # The ID may hold letters, digits, _ and -, at most 100. The timestamp is 1 to 12 digits, 0 to 9.
    # Refuse a time that is more than TOLERANCE seconds away, before or after. Then compare the expected signature
    # with every one in the header (they are separated by spaces), using hmac.compare_digest on bytes.
    return True
'''))
edit("app.py",
     ("    body = await request.body()\n    if not verify", "\n\napp.mount(", '''    # TODO step 2: check the signature of the raw body (request.app.state.secret), or answer 401.
    # Store the event with store() in a thread. A ValidationError is a 400. Then answer with the ID and "new".
    # This version does the work while the shop is waiting, and believes everybody.
    event = Event.model_validate_json(await request.body())
    await triage(app.state.claude, Ticket.model_validate(event.data).text)
    return {"id": request.headers["webhook-id"], "new": True}
'''))
edit("jobs.py",
     ("    now = time.time() if now is None else now\n    with db:  # commits", "# [/accept]", '''    # TODO step 2: run INSERT in a transaction (with db:). rowcount says whether a row was added.
    return False
'''),
     ('CLAIM = """UPDATE jobs', "\n\ndef claim(", '''# TODO step 3: one UPDATE that finds the next job and marks it as running. It adds 1 to attempts and sets lease and
# lease_until. Next is: queued and run_at has come, or running and lease_until is over. The smallest run_at first.
CLAIM = """UPDATE jobs SET status = 'running', attempts = attempts + 1, lease = :lease, lease_until = :until
           WHERE event_id = (SELECT event_id FROM jobs WHERE :now IS NULL)
           RETURNING event_id, kind, payload, attempts, lease"""
'''),
     ("    now = time.time() if now is None else now\n    with db:  # all or nothing", "\n\ndef try_later(", '''    # TODO step 3: set status, outcome and finished, and clear the lease, but only WHERE the lease is still ours.
    # TODO step 5: in the same transaction, INSERT a job of the kind "callback" with an ID of its own, if callback is
    # given and the first statement has changed a row.
    return False
'''))
edit("worker.py",
     ("        if run.unsure:", "        answer = run.text", '''        # TODO step 4: raise Unsure if run.unsure holds something.
'''),
     ("    body = json.dumps(job.payload).encode()", "\n\ndef news(", '''    # TODO step 5: POST the payload as JSON to tools.callback_url, with signed_headers() for exactly these bytes and
    # job.event_id. Do not follow redirects. Raise for every answer that is not 2xx.
    return {}
'''),
     ("    wait = 0.0\n    try:", '    if status == "queued":', '''    wait = 0.0
    # TODO step 4: raise GaveUp if the job has had more attempts than MOST allows. Give the work JOB_SECONDS.
    # After any Exception ask problem_of(). Without retry, or after the last attempt: status "dead". Otherwise:
    # status "queued" and wait RETRY_SECONDS, doubled after each attempt, times random.uniform(0.5, 1).
    # In both cases, the outcome is problem.model_dump().
    status, outcome = "done", await WORK[job.kind](tools, job)
'''))
(OUT / "ticket_state.py").write_text('''"""Is a ticket closed? The events that tell us may arrive twice and in the wrong order."""
import sqlite3


# TODO challenge: remember the state of each ticket in a table of its own.
def record(db: sqlite3.Connection, ticket_id: str, version: int, closed: bool) -> None:
    """version counts the changes of a ticket at the sender. The highest one tells the truth."""


def is_closed(db: sqlite3.Connection, ticket_id: str) -> bool:
    return False
''')
