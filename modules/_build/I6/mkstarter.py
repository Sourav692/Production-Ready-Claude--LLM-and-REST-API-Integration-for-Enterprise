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
EDITED = {"test_agent.py", "contracts.py", "tracing.py", "first_call.py", "agent.py", "crm_client.py", "worker.py",
          "app.py", "where_time_went.py"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix in (".py", ".md", ".txt") and path.name not in EDITED:
        shutil.copy(path, OUT)

edit("test_agent.py",
     ("def test_stops_at_max_turns():", "# [/mine]", '''# TODO step 2: write three tests.
#
# test_stops_at_max_turns: Claude asks for another order in every turn, and Limits(turns=3) ends it.
#   Check the reason, the number of requests to Claude, and the number of tool calls that were run.
#
# test_two_lookups_run_at_the_same_time: Claude asks for two orders in one answer.
#   Each lookup waits at an asyncio.Barrier(2) until the other one is there, for at most one second.
#   Check that no call failed, and that Claude gets both results, in its own order.
#
# test_a_cut_off_answer_runs_no_tool: the stop reason is max_tokens, although a tool call is in the answer.
#   Check that the tool did not run, and that Claude was not asked again.
'''))
edit("contracts.py",
     ("    found = sorted(Draft202012Validator", "\n# [/problems]", '''    # TODO step 3: one line for each error of the validator: where it is (e.json_path), and what is wrong.
    # e.message quotes the value, except when a required field is missing. For the rest, use e.validator.
    return []'''),
     ("ORDER = {", "ORDERS_PAGE = {", '''# TODO step 3: our code reads id, customer_id, status, amount, refunded and created_at.
# The two amounts are whole rupees, and created_at starts like 2026-11-20T.
ORDER = {
    "type": "object",
}
'''),
     ("SALESFORCE_PAGE = {", "\n# [/salesforce]", '''# TODO step 3: done and records are required. There is at least one record, with Id, Subject and Status.
# Subject may be null. If done is false, nextRecordsUrl must be there too.
SALESFORCE_PAGE = {
    "type": "object",
}'''))
edit("tracing.py",
     ("    context = W3C.extract(", "    with tracer.start_as_current_span(", '''    # TODO step 5: with a parent, read the context from it: W3C.extract({"traceparent": parent}).
    context = None
'''),
     ("    with tracer.start_as_current_span(", "\n# [/span]", '''    # TODO step 4: by default, the text of an exception gets into the span. Switch off both ways,
    # mark the span as failed with the class name of the exception, and raise it again.
    with tracer.start_as_current_span(name, context, kind):
        note(facts or {})
        yield'''),
     ("    carrier = {}", "\n# [/carry]", '''    # TODO step 5: W3C.inject(carrier) writes the address of the current span into a dict.
    return None'''),
     ('    text = json.dumps({"system"', "\n# [/prompt]", '''    # TODO step 4: put the three parts into one JSON text (ensure_ascii=False, indent=2).
    # The version is the start of its SHA-256, 12 characters. Write the text into the file below, if it is new.
    # Path(os.getenv("TRACE_DIR")) / "prompts" / f"{version}.json"
    return "unknown"'''))
edit("first_call.py",
     ('    note({"resolvedesk.cost_usd": dollars})', '    log.info("claude request_id=%s model',
      '''    # TODO step 4: note the cost as resolvedesk.cost_usd.
'''))
edit("agent.py",
     ('    name = block.name if block.name in tools else "unknown"', "\n\n\nasync def answer_call(", '''    # TODO step 4: a span "execute_tool <name>" with gen_ai.operation.name, gen_ai.tool.name and gen_ai.tool.call.id.
    # Claude can invent a name that is not in tools. Write "unknown" then.
    return await answer_call(tools, block, run)'''))
edit("crm_client.py",
     ("            if here := traceparent():", "            r = await self.http.request(", '''            # TODO step 5: add the header traceparent, if there is an address.
'''))
edit("worker.py",
     ("              SpanKind.CONSUMER, parent=job.trace):", "\n        await one_attempt(", '''              SpanKind.CONSUMER):  # TODO step 5: go on with the trace that is stored in the job'''))
edit("app.py",
     ('        if scope["type"] == "http":\n            scope["headers"]', "        await super().__call__(", '''        # TODO step 5: remove traceparent, tracestate and baggage from scope["headers"], a list of (name, value).
        # Names are lower-case bytes. scope["type"] is also "lifespan" once, and then there are no headers.
'''))
(OUT / "where_time_went.py").write_text('''"""Which work took the time of a ticket? python where_time_went.py evt_ticket_701"""
from show_trace import Span, load

# TODO challenge: write where(spans: list[Span]) -> list[tuple[str, float]]. The task is in the lesson.
''')
