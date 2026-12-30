"""Make code/starter from code/solution. Run it after every change to the solution."""
import shutil
from pathlib import Path

CODE = Path(__file__).resolve().parent / "code"
SOL, OUT = CODE / "solution", CODE / "starter"


def edit(name, *changes):
    """Each change is (start, end, new): replace from start up to, not including, end."""
    s = (SOL / name).read_text(encoding="utf-8")
    for start, end, new in changes:
        assert s.count(start) == 1, (name, start, s.count(start))
        i = s.index(start)
        s = s[:i] + new + s[s.index(end, i + 1):]
    (OUT / name).write_text(s, encoding="utf-8")


OUT.mkdir(exist_ok=True)
EDITED = {"measure.py", "capacity.py", "ramp.py", "worker.py", "crm_client.py", "drills.py", "recovery.py", "DESIGN.md"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix in (".py", ".jsonl", ".json") and path.name not in EDITED:
        shutil.copy(path, OUT)

edit("measure.py",
     ("    return sorted(values)", "\n\ndef enough", '''    return sum(values) / len(values)  # TODO step 2: this is the average. Sort the values and take the one at the right place
'''),
     ("    last = max(work", '    ours = [s for s', '''    last = work[0]  # TODO step 2: a ticket can have several attempts. Take the one that ended last
'''),
     ("    cached = sum(", "    return Ticket(last.end", '''    cached = 0  # TODO step 2: the sum of "gen_ai.usage.cache_read.input_tokens" of all spans in sdk. It can be missing
'''),
     ("    ended = [t for t in tickets if", "    if not ended", '''    ended = tickets  # TODO step 2: only the tickets with the status "done" or "dead"
'''))

edit("capacity.py",
     ("        return self.per_second * self.seconds", "\n    def per_minute", '''        return 0  # TODO step 3: how many calls are open at the same time?
'''),
     ("        calls = self.per_second * 60", "# [/load]", '''        # TODO step 3: a dict with the three NAMES as keys. Cached input does not count
        return dict.fromkeys(NAMES, 0)
'''),
     ("    shares = {name: need", "    if slots:", '''    shares = dict.fromkeys(NAMES, 0)  # TODO step 3: what load.per_minute() needs, divided by LIMITS[tier]
'''),
     ("    name, share = max(", "# [/first]", '''    return "requests", 1  # TODO step 3: the name with the largest share, and 1 / share
'''))

edit("ramp.py",
     ("        await asyncio.sleep(planned - clock())", "        inside += 1", '''        # TODO step 4: wait until the planned time
'''),
     ("        # from the planned time: if we", "    async def count", '''        # TODO step 4: planned is when the customer wanted an answer. Measure both times from there
        return Result(None, 0, end)

'''))

edit("worker.py",
     ("    return RETRY_SECONDS * 2 ** (attempt - 1) * (0.8", "\n\ndef patience", '''    return RETRY_SECONDS * 2 ** (attempt - 1) * (0.5 + 0.5 * luck)  # TODO step 5: too short, if we are unlucky
'''))

edit("crm_client.py",
     ("            if self.breaker and not self.breaker.allow()", "            wait = random", '''            # TODO step 6: if there is a breaker, and it does not allow the request, raise problem. If there is no problem yet,
            # raise httpx.ConnectError(f"{self.name}: breaker open, nothing was sent")
'''),
     ("        if self.breaker:\n            self.breaker.record(ok)", "    # [/request]", '''        pass  # TODO step 6: tell the breaker, if there is one
'''))

edit("drills.py",
     ('    return {"the fault happened: the same event came again', "\n\ndef crash", '''    # TODO step 7: the fault happened, every delivery was accepted, only one was new, one job and one refund.
    # The names of the numbers are at the end of run_webhook
    return {"not written yet": False}
'''),
     ('    return {"the fault happened: the money was gone', "\n\ndef rollback", '''    # TODO step 7: paid, but not noted. Then a second worker finished the job. One refund
    return {"not written yet": False}
'''),
     ('    return {"the fault happened: tickets got the bad', "# [/claims]", '''    # TODO step 7: tickets got the bad version, the guard went back, new tickets came and none got the bad version, and all of
    # it took less than 5 minutes, with the longest wait for the timer (GUARD_EVERY)
    return {"not written yet": False}
'''))

edit("recovery.py",
     ("    return min(slots / seconds, most)", "\n\ndef catch_up", '''    return ...  # TODO challenge
'''),
     ("    waiting = per_second * outage", "\n\ndef slots_for", '''    return ...  # TODO challenge
'''),
     ("    needed = per_second + per_second", "# [/recovery]", '''    return ...  # TODO challenge
'''))

(OUT / "DESIGN.md").write_text("""# ResolveDesk v3: design

TODO step 7: replace every TODO. About two pages. The reader is critical and has ten minutes.

## Problem

TODO: who has which problem, and what does a mistake cost?

## Constraints

TODO: what could you not choose? Name at least four.

## Architecture

```mermaid
flowchart LR
    Shop -- signed webhook --> App
    App --> TODO
```

## Decisions

TODO: at least three. For each: what you chose, what it costs you, and the alternative.

**A queue between webhook and agent.** TODO. Not chosen: TODO, because TODO.

## Numbers

TODO: what you measured, what you calculated, what you assumed. Say which is which.

## Failures

| Drill | Promise | Result | Proof |
|---|---|---|---|
| Claude is down for 10 minutes | TODO | TODO | `evidence/outage.txt` |

## Not tested

TODO: what was a mock?

## Ten times the load

TODO: what breaks first, with a number? What do you do first?
""", encoding="utf-8")
print("starter written")
