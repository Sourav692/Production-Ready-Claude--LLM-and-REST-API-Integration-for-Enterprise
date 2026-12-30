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
EDITED = {"first_call.py", "batch.py", "orders_mcp.py", "mcp_tools.py", "agent_sdk_demo.py", "pins.py"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix in (".py", ".jsonl", ".json") and path.name not in EDITED:
        shutil.copy(path, OUT)

edit("first_call.py",
     ("    return dollars and dollars * (BATCH", "# [/cost]", '''    return dollars  # TODO step 2: times BATCH, if usage.service_tier is "batch". No price (None) stays None
'''))

edit("batch.py",
     ("    try:\n        answer = text_of(finished(msg))", "\n\nPASSING =", '''    # TODO step 2: finished(msg) raises ClaudeStopped with a reason. "schema_enforcement_failed" may go "again", all other
    # reasons are for a "person". Then check(answer, prompt.output, lambda found: rules(found, text)) gives (labels, problems)
    return "done", text_of(msg), None
'''),
     ('        case "expired":\n            return "again"', "# [/sort]", '''        case _:  # TODO step 2: expired, errored and canceled need three different answers. result.error.error.type is the
            # kind of an error. The kinds in PASSING may go "again", all others are "broken"
            return "again", None, result.type
'''),
     ("    with db:  # first write down what we are going to do", '    print(f"batch {made.id}', '''    # TODO step 3: this order loses the batch if the program ends after create. Write the row (batch_id stays NULL) and the
    # tickets first, then create, then the ID. Use gate.client.with_options(max_retries=0, timeout=600).
    # After a status below 500, call undo(gate, db, number) and raise. After anything else, only raise
    made = await gate.client.messages.batches.create(requests=requests)
    with db:
        number = db.execute("INSERT INTO batches (batch_id, created, tickets, prompt, spend_row) VALUES (?, ?, ?, ?, ?)",
                            (made.id, time.time(), len(rows), prompt.version, money)).lastrowid
        db.executemany("UPDATE tickets SET state = 'sent', batch = ?, tries = tries + 1 WHERE id = ?",
                       [(number, row["id"]) for row in rows])
'''))

edit("orders_mcp.py",
     ("        try:\n            claims = jwt.decode(token", "# [/token]", '''        # TODO step 4: jwt.decode with the key, algorithms=["HS256"], the issuer, audience=self.url and
        # options={"require": ["exp", "iss", "aud", "sub", "client_id", "scope"]}. After jwt.InvalidTokenError, log only the
        # name of the error and return None. A sub that is not like cust_001 gives None too. Otherwise an AccessToken
        return None
'''),
     ("        caller = get_access_token()", "        try:\n            return Redactor()", '''        # TODO step 4: get_access_token() gives the caller, or None. No caller: raise ToolProblem("Nobody is logged in.")
        # The customer is caller.subject
        tools = {tool.name: tool for tool in order_tools(state["orders"], "cust_001")}
'''))

edit("mcp_tools.py",
     ('        return {"name": self.name', "\n\ndef remote_tool", '''        return super().definition()  # TODO step 5: the same keys, but input_schema is transform_schema(self.schema)
'''),
     ("        result = await server.call_tool(", "    hints =", '''        # TODO step 5: await server.call_tool(offered.name, wanted.root). If result.is_error, raise ToolError with the text
        # of result.content. Otherwise give result.structured_content
        raise ToolError("not ready")

'''),
     ("    if missing := [name", "\n\n@asynccontextmanager", '''    # TODO step 5: a wanted tool that is not offered: raise LookupError. Give only the wanted tools, in this order
    return [remote_tool(server, tool) for tool in offered.values()]
# [/tools_of]
'''.replace("# [/tools_of]\n", "")))

edit("agent_sdk_demo.py",
     ("        tools=[],", "\n\ndef naive", '''        mcp_servers=server(url, token), allowed_tools=[f"mcp__orders__{name}" for name in TOOLS],
        # TODO step 6: no built-in tools, only our MCP server, refuse instead of ask, no settings of this computer, plain
        # prompts, and limits for turns and money. The names of the options are in lesson 5
        cwd=folder, env={"CLAUDE_CONFIG_DIR": str(Path(folder, "config")), "ENABLE_TOOL_SEARCH": "false",
                              "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "CLAUDE_CODE_MAX_RETRIES": "1"})
'''),
     ('                    if isinstance(message, SystemMessage)', "                    if isinstance(message, ResultMessage)", '''                    # TODO step 6: the SystemMessage with subtype "init" has data["mcp_servers"]. If one of them does not have
                    # the status "connected", raise AgentStopped("no tools", run)
'''),
     ('    if end.subtype != "success":', "    run.text =", '''    # TODO step 6: another subtype than "success", is_error, another stop_reason than "end_turn" and an empty result are not
    # answers. Raise AgentStopped with the subtype, "refusal" or "api error"
'''))

edit("pins.py",
     ("    count = Counter(", "# [/usable]", '''    # TODO challenge: four kinds of problems: "missing: x", "new: x", "changed: x" and "twice: x"
    return offered, []
'''))
print("starter written")
