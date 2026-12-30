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
EDITED = {"gateway.py", "spend.py", "local_model.py", "first_call.py", "repair.py", "agent.py", "app.py", "worker.py"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix == ".py" and path.name not in EDITED:
        shutil.copy(path, OUT)

edit("gateway.py",
     ("    if isinstance(e, SPENT):", "\n\ndef healthy", '''    # TODO step 2: False for SPENT. For another APIStatusError, look at e.status_code: 429 and everything from 500 on is
    # temporary. No answer at all is temporary too: APIConnectionError, httpx2.TransportError, TimeoutError, ProviderDown.
    return False
'''),
     ("    return not temporary(e) or isinstance(e, anthropic.RateLimitError)", "\n\n\ndef why", '''    # TODO step 2: a failure that is not temporary says nothing bad about the model. A RateLimitError neither.
    return True'''),
     ("        if self.open_until is None:\n            return True", "\n    def record(self, ok: bool) -> None:\n        if ok:", '''        # TODO step 2: closed: True. Open and too early: False. After that, this one request is the test: move open_until
        # one cooldown into the future, so that all others keep waiting, and return True.
        return True
'''),
     ("        if ok:\n            self.failures, self.open_until", "# [/breaker]", '''        # TODO step 2: a success closes the breaker and forgets the failures. A failure counts, and from the threshold on,
        # it opens the breaker for one cooldown.
        pass
'''),
     ("# [rate]", "class Unavailable", ""),
     ("from collections import deque\n", "from collections.abc", ""),
     ("    text = json.dumps([body", "\n\ndef never_arrived", '''    # TODO step 4: write tools, system and messages as JSON (blocks from the SDK need default=lambda b: b.model_dump()).
    # Take out long base64 data and count it as 15,000 tokens for each file. Guess one token for three bytes of the rest.
    # Ask price() as if the whole prompt was written to the cache and the answer was as long as max_tokens.
    return 0.0
'''),
     ("        models = [body", "    # [/first]", '''        # TODO step 3: one model after the other, the one in body["model"] first. In a tool loop, only that one.
        # - Not approved by self.tenant, or breaker open: go on with the next. Keep the reason in a list.
        # - Not temporary, and it is the first trouble: raise. Our mistake is the same for everybody.
        # - An OverBudget: log.error("gateway limit %s", e), so that somebody hears of it.
        # - Every other expected failure: go on. Remember the first temporary one.
        # - An answer after some trouble: log.warning and note({"resolvedesk.fallback": ...}).
        # - Nobody is left: raise the first temporary failure, or Unavailable.
        return await self.one(body, send)
'''),
     ("                spend.settle(self.db, row, 0)", "            raise\n", "                pass  # TODO step 4: settle this row with 0 dollars. After a timeout, we cannot know\n"),
     ("        row = spend.reserve(", "        try:\n", "        row = 0  # TODO step 4: reserve most(model, body) dollars for this tenant. This may raise OverBudget\n"),
     ("        if (dollars := cost(", "\n    # [public]", '''        pass  # TODO step 4: settle the row with the cost of msg.model. An unknown price keeps the reservation
'''))

edit("spend.py",
     ("WHERE (SELECT coalesce", "\n\ndef reserve", 'WHERE true"""  # TODO step 4: only if the sum of this tenant for this day, plus :most, is not over :limit\n'),
     ("    if row.rowcount == 0:", "    return row.lastrowid", "    # TODO step 4: no new row means that the limit is reached. Raise OverBudget\n"),
     ("    with db:\n        db.execute(\"UPDATE", "# [/reserve]", "    # TODO step 4: write the real dollars into this row, and settled = 1\n"))

edit("local_model.py",
     ("    system = body[\"system\"] if", "\n\ndef to_message", '''    # TODO step 5: build the request for POST /api/chat. Take the system text and text_only() of each message.
    # - A schema (see output_config) goes into "format", and as text behind the system prompt.
    # - CONTEXT minus one third of the bytes of all messages is the room for the answer. Under 500, raise CannotDo.
    # - "stream" and "think" are False. options are num_ctx and num_predict (the smaller one of room and max_tokens).
    raise CannotDo("not written yet")
'''),
     ("    if model.endswith(\"cloud\"):", "    try:\n", "    # TODO step 5: refuse a model that ends with \"cloud\". It would run on the servers of Ollama\n"),
     ("        if answer.status_code == 429", "        return to_message", "        # TODO step 5: 429 and everything from 500 on is ProviderDown. Any other status that is not 200 is CannotDo\n"),
     ("    except (httpx.TransportError, ValueError", "        raise ProviderDown(type(e)", "    except httpx.TransportError as e:  # TODO step 5: an answer with another shape is a failure too\n"))

TODO6 = "  # TODO step 6: the price of the model that has answered"
edit("first_call.py",
     ("    usage, dollars = msg.usage, cost(msg.model", "    details =", f"    usage, dollars = msg.usage, cost(MODEL, msg.usage){TODO6}\n"),
     ('    note({"resolvedesk.cost_usd": dollars, ', "    log.info(\"claude request_id", '    note({"resolvedesk.cost_usd": dollars})  # TODO step 6: and the model, as resolvedesk.model\n'))
edit("repair.py",
     ("import ClaudeStopped, call", "\nT = TypeVar", "import MODEL, ClaudeStopped, call_claude_async, cost, log, text_of\n"),
     ("    dollars = cost(msg.model", "    if dollars", f"    dollars = cost(MODEL, msg.usage){TODO6}\n"))
edit("agent.py",
     ("import ClaudeStopped, call", "from tracing", "import MODEL, ClaudeStopped, call_claude_async, cost, log, text_of\n"),
     ("        dollars = cost(msg.model", "        self.turns", f"        dollars = cost(MODEL, msg.usage){TODO6}\n"),
     ('        options["model"] = msg.model', "        if msg.stop_reason", "        # TODO step 6: the model that has started this loop also finishes it. Put it into options\n"))

OLD = "AsyncAnthropic(timeout=60, max_retries=2, middleware=[guard_claude])"
edit("app.py",
     ("    async with gateway.connect() as client", "        http.event_hooks", f"    # TODO step 7: gateway.connect() takes the place of AsyncAnthropic(...)\n    async with {OLD} as client, orders_http() as http:\n"),
     ("from anthropic.lib.streaming", "from fastapi import Depends", "from anthropic import AsyncAnthropic\nfrom anthropic.lib.streaming import AsyncMessageStream\n"),
     ("OverAllowance, allowance, count_http", "\nfrom repair", "OverAllowance, allowance, count_http, guard_claude"),
     ("            *gateway.FAILURES)", "\n\n\ndef problem_for", "            )  # TODO step 7: add everything in gateway.FAILURES"),
     ("AgentStopped, OverAllowance, OverBudget)):", "\n        return 502", "AgentStopped, OverAllowance)):  # TODO step 7: and OverBudget"))
edit("worker.py",
     ("    async with (gateway.connect() as claude,", "                orders_http()", f"    # TODO step 7: gateway.connect() takes the place of AsyncAnthropic(...)\n    async with ({OLD} as claude,\n"),
     ("import httpx\n", "from opentelemetry", "import httpx\nfrom anthropic import AsyncAnthropic\n"),
     ("count_http\n", "from ticket_state", "count_http, guard_claude\n"))
