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
EDITED = {"orders_api.py", "crm_client.py", "refund_tools.py", "agent.py"}
for path in SOL.glob("*.py"):
    if path.name not in EDITED | {"pay_once.py"}:
        shutil.copy(path, OUT)
edit("orders_api.py",
     ("    row = db.execute(\"SELECT fingerprint", "# [/keys]", '''    # TODO step 2: look for (who, key) in the table idempotency_keys.
    # Unknown: return None. Known with another fingerprint: HTTPException(422, "... already used ...").
    # Otherwise return the saved answer: RefundOut.model_validate_json(row["answer"]).
    return None
'''),
     ("        refund = earlier_answer(db, who,", "        db.execute(\"COMMIT\")  # the refund", '''        # TODO step 2: if there is a key, ask earlier_answer() first. Found: return that answer again, with the
        # header Idempotent-Replayed: true. New: pay, and save the key with refund.model_dump_json().
        # Why must both happen between BEGIN and COMMIT?
        refund = pay(db, caller, order_id, body.amount)
'''))
edit("crm_client.py",
     ("import random\n", "\nimport httpx", "import random\nfrom uuid import uuid4  # TODO step 3: remove it, when idempotency_key is right\n"),
     ("    return hashlib.sha256(", "# [/key]", '''    # TODO step 3: a random name is new on every run. Build it from the four parts.
    # json.dumps([...]) keeps the parts apart, hashlib.sha256(...).hexdigest() gives a fixed length.
    return uuid4().hex
'''),
     ("        for attempt in range(1, self", "# [/request]", '''        # TODO step 3: try up to self.max_attempts times, but only if the request is safe to repeat.
        # Repeat after httpx.TransportError and after a status in RETRYABLE. Raise everything else at once.
        # Wait random.uniform(0, x) seconds with x = 0.5, 1, 2, 4, then 8. Add the number in Retry-After, if there
        # is one. If the wait is longer than MOST_WAIT, give up. Log every failed attempt. At the end, raise the error.
        r = await self.http.request(method, url, **kw)
        r.raise_for_status()
        return r
'''))
edit("refund_tools.py",
     ("        if wanted.amount_inr > MOST_INR:", '    return Tool("refund_order"', '''        # TODO step 4, in this order:
        # 1. Over MOST_INR: ToolError that says that nothing was paid and that a colleague decides.
        # 2. own_order() checks the owner. If it fails with httpx.HTTPError or TokenError, nothing was paid. Say so.
        # 3. The key: TENANT, ticket, "refund", order_id. Then orders.refund().
        # 4. 409, 422 and other clear refusals: a ToolError with helpful words. 429, 5xx and no answer: let them out.
        # 5. Return refund_id, order_id and refunded_inr.
        raise ToolError("Refunds are not possible yet.")

'''))
edit("agent.py",
     ("        content = call.error = UNKNOWN if", '    log.info("tool name=', '''        # TODO step 5: "this did not work" is a wrong statement about a call that writes. Use UNKNOWN for those.
        content = call.error = BROKEN
'''),
     ("    if not any(block.name in tools and tools", "# [/run_all]", '''    # TODO step 5: this is right for reading. If one of the wanted calls writes, run all of them one after the other.
    # After an UNKNOWN outcome, do not run the rest: each of them gets a result with NOT_RUN and is_error.
    return await asyncio.gather(*(run_tool(tools, block, run) for block in wanted))
'''))
