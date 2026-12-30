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
EDITED = {"agent.py", "order_tools.py", "app.py"}
for path in SOL.glob("*.py"):
    if path.name not in EDITED | {"runner_agent.py"}:
        shutil.copy(path, OUT)
edit("order_tools.py",
     ("    order_id: str = Field(pattern", "\n\nclass ListOrders", '''    # TODO step 2: this ID ends up in a URL. Accept only ord_ and four digits (pattern=...).
    order_id: str = Field(description="Copied from the customer, such as ord_0123")
'''),
     ('GET_ORDER = """', "# [/inputs]", '''# TODO step 2: for each tool: what it does, when to use it, when to use the other one, what it returns, its limits.
GET_ORDER = "Gets an order."

LIST_ORDERS = "Lists orders."
'''),
     ("        try:\n            order = await orders.get_order", "    async def list_orders", '''        # TODO step 2: this shows the order of anybody. Raise ToolError, in the same words, if there is no such order
        # (404) or if it belongs to somebody else. Let every other error out. Return short(order).
        return await orders.get_order(wanted.order_id)

'''),
     ("        found = []\n", "    return [Tool(", '''        # TODO step 2: orders.list_orders(customer_id) yields the orders, newest first: async for order in ...
        # Filter by wanted.status, stop after MOST, and say in more_exist whether there are more.
        return {"orders": [], "more_exist": False}

'''))
edit("agent.py",
     ("    while True:\n", "# [/loop]", '''    # TODO step 3: this sends one request and ignores what Claude asks for. Make it a loop:
    # end_turn: put the text into run.text and return.
    # tool_use: check_limits(run, limits, wanted), then run_tool() for all wanted blocks at the same time.
    #   Then add two messages: the assistant's content unchanged, and one user message with all results.
    # ClaudeStopped: raise AgentStopped, and run nothing. Only after schema_enforcement_failed, ask again.
    # Count every reply with run.count(), the unusable ones too (e.message).
    msg = await call_claude_async(client, messages, system=system, tools=definitions, **options)
    run.count(msg)
    run.text = text_of(msg)
'''),
     ("    if run.turns >= limits.turns:", "# [/limits]", '''    # TODO step 4: raise AgentStopped with max_turns, max_dollars or repeated_call.
    # A repeated call has the same name and the same input as earlier calls, or as another one in wanted.
'''),
     ('    run, stop = Run(), "error"', "# [/run_agent]", '''    # TODO step 4: stop after limits.seconds with AgentStopped("max_seconds", run).
    # Log one line at the end, also after a failure: agent stop=... turns=... calls=... failed=... cost=...
    run = Run()
    await loop(client, system, question, tools, limits, run, **options)
    return run
'''),
     ("    try:\n        return tool.input.model_validate(given)", "\n\nasync def run_tool", '''    # TODO step 5: check the input with model_validate. For a ValidationError, raise a ToolError that names
    # the field and the problem.
    return tool.input.model_construct(**given)
'''),
     ("    try:\n        if block.name not in tools:", '    log.info("tool name=', '''    # TODO step 5: Claude learns nothing from these errors. Name the available tools if this one does not exist.
    # Pass on the text of a ToolError. For everything else, log the cause and answer BROKEN.
    # A tool may take TOOL_SECONDS at most.
    try:
        tool = tools[block.name]
        content = json.dumps(await tool.run(check_input(tool, block.input)))
    except Exception as e:
        content = call.error = f"Tool failed: {type(e).__name__}"
'''))
edit("app.py",
     ('    if isinstance(e, AgentStopped) and', "    if isinstance(e, (TimeoutError", '''    # TODO step 6: AgentStopped is timeout (504) if the reason is max_seconds, and needs_person (502) otherwise.
    if isinstance(e, (ClaudeStopped, TriageError, RepairFailed)):
        return 502, Problem(code="needs_person", retry=False)
'''),
     ("    run = await ask(request.app", "# [/ask]", '''    # TODO step 6: ask() from order_tools.py does the work. The clients are in request.app.state.
    raise HTTPException(501, "not written yet")
'''))
