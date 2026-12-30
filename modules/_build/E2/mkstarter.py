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
EDITED = {"approvals.py", "refund_tools.py", "redact.py", "agent.py", "worker.py", "triage.py", "app.py", "rotate.py"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix == ".py" and path.name not in EDITED:
        shutil.copy(path, OUT)

edit("approvals.py",
     ("    with db:\n        db.execute(PROPOSE", "    return find(db, key)", '''    # TODO step 2: write PROPOSE above, one INSERT ... SELECT, and execute it here in "with db:".
    # - id is "apr_" and the first 12 characters of the key. created is now, or time.time() if now is None.
    # - The refund is small if amount <= MOST_INR, and amount plus the sum of the last DAY seconds is <= MOST_DAY_INR.
    #   The sum holds the rows of this customer that the rules have approved, without the failed ones.
    # - Small: status 'approved', decided_by 'rules'. Otherwise: 'pending' and NULL.
    # - ON CONFLICT DO NOTHING. SQLite needs a WHERE before it if the rows come from a SELECT.
'''),
     ('PROPOSE = """', "def propose", 'PROPOSE = ""  # TODO step 2: see propose()\n\n\n'),
     ("    now = time.time()\n    with db:  # all", "\n# [/decide]", '''    # TODO step 3: in one "with db:" block
    # - UPDATE the row to the new status, decided_by "person:" and who, decided now. Only if it is still 'pending'.
    #   RETURNING * and fetchall() tell you whether that was so.
    # - If it was, and the status is approved: execute jobs.INSERT with (id, "refund", payload, now, now, traceparent()).
    #   The payload is JSON with ticket_id and refund, which is the ID of the row. No amount.
    return None'''))

edit("refund_tools.py",
     ("            order = await own_order(", "        except (httpx.HTTPError", "            await own_order(orders, customer_id, wanted.order_id)  # TODO step 2: order = ...\n"),
     ("        row = approvals.find(db, key)", '    return Tool("refund_order"', '''        # TODO step 2: from here on, the row decides. Keep what own_order() returns above, as order.
        # - approvals.find(db, key). None: raise ToolError(NOT_LEFT) if the order is cancelled, or if less than
        #   the amount is left. Otherwise approvals.propose(...).
        # - Another amount in the row: the ToolError "This ticket already has a refund ..." from below.
        # - The row is approved: row = await approvals.pay(db, orders, row). For an HTTPStatusError, keep the two rules
        #   from below: 429 and 5xx go up, everything else becomes "Nothing was paid, because of a problem on our side".
        # - return outcome(row). Then the limit and the payment below can go.
        if wanted.amount_inr > approvals.MOST_INR:
            raise ToolError(f"Nothing was paid. More than INR {approvals.MOST_INR} needs a colleague. Tell the customer "
                            "that a colleague will decide. Do not try a smaller amount.")
        try:
            refund = await orders.refund(wanted.order_id, wanted.amount_inr, key)
        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            if status == 429 or status >= 500:
                raise  # the money may be on its way, see UNKNOWN in agent.py
            if status == 409:
                raise ToolError(NOT_LEFT) from e
            if status == 422:
                raise ToolError("This ticket already has a refund for this order with another amount. Nothing more "
                                "was paid. Do not try again. Say that a colleague will check it.") from e
            log.error("refund refused status=%d", status)  # such as 403: our login may not do this
            raise ToolError("Nothing was paid, because of a problem on our side. A colleague will do it.") from e
        return {"status": "paid", "order_id": refund["order_id"], "asked_inr": refund["amount"],
                "refunded_inr": refund["amount"]}

'''))

edit("redact.py",
     ('    ("CARD", re.compile(', "]\nNEVER_BACK", '''    ("CARD", re.compile(r"\\b\\d(?:[ -]?\\d){12,18}\\b")),
    # TODO step 4: numbers beside a card make a longer run of digits. Allow up to 31 digits, and no letter beside them.
    ("PHONE", re.compile(r"(?<!\\w)(?:\\+91[ -]?)?[6-9]\\d{4}[ -]?\\d{5}(?!\\w)")),
    # TODO step 4: 10 digits, the first one 6 to 9, with up to two of space . ( ) - before each other digit. In front:
    # perhaps +91, 0091, 91 or 0 with one separator, and perhaps a bracket.
'''),
     ('    text = INVISIBLE.sub("", text)', "\n# [/clean]", '''    # TODO step 4: remove INVISIBLE. Then write every decimal digit as 0 to 9: unicodedata.decimal(c, c) gives its value.
    return text'''),
     ('    groups = list(re.finditer', "\n\n\ndef digits_of", '''    # TODO step 4: the card can have other numbers beside it. Try every run of whole groups of digits. Keep the runs with
    # 13 to 19 digits that pass luhn(), and return the longest one.
    return text if 13 <= len(digits_of(text)) <= 19 and luhn(digits_of(text)) else None'''),
     ("        digits = digits_of(value)", "        number = sum(", '''        same = value  # TODO step 4: one spelling for each kind. EMAIL: lower case. PHONE: the last 10 digits. CARD: digits
'''),
     ("        if readers_own and not", "        return token", '''        self.back.setdefault(token, value)  # TODO step 4: only if readers_own, and never for NEVER_BACK
'''),
     ("        if isinstance(value, str):\n", "\n    def restore", '''        # TODO step 4: redact a str. Go into every dict and list. Return everything else as it is.
        return value
'''),
     ('    return LINK.sub(', "\n# [/links]", '''    # TODO step 5: replace every LINK with "[link removed]", unless its host m[1] is in OUR_HOSTS.
    return text'''),
     ("        return Redactor().redact(super()", "\n\n\ndef safe_logging", '''        return super().format(record)  # TODO step 5: redact the finished line'''))

edit("agent.py",
     ("        content = json.dumps(run.mask", "\n", "        content = json.dumps(data, ensure_ascii=False)  # TODO step 5: run.mask.data(data)"),
     ('    messages = [{"role": "user", "content": run.mask', "\n", '    messages = [{"role": "user", "content": question}]  # TODO step 5: redact it. The reader wrote it'),
     ("            run.text = run.mask.restore(", "\n", "            run.text = text_of(msg)  # TODO step 5: without_links() first, then run.mask.restore()"))

edit("triage.py", ("    text = Redactor()", "\n", "    # TODO step 5: redact the text. Nobody reads an answer here, so nothing has to be restored"))

edit("worker.py",
     ('    row = approvals.find(tools.db, job.payload["refund"])', "\n# [/approved]", '''    # TODO step 3: find the row by its ID. If it is approved: check with own_order() that the order still belongs to the
    # customer, then approvals.pay(). Return {"refund": status, "order_id": ..., "amount_inr": ...} from the row.
    raise NotImplementedError'''),
     ('WORK = {"ticket"', "\n", 'WORK = {"ticket": work_on_ticket, "callback": send_callback}  # TODO step 3: "refund": pay_approved'))

edit("app.py",
     ('    messages = [{"role": "user", "content": f"<ticket>', "\n    async with", '''    # TODO step 5: redact body.text. The colleague who reads the draft has the ticket, so nothing is restored
    messages = [{"role": "user", "content": f"<ticket>\\n{body.text}\\n</ticket>"}]'''),
     ("def keys_in(", "def check_key(", ""),
     ("    given = bearer.credentials", "# [/keys]", '''    # Challenge: two keys at the same time
    if bearer is None or not hmac.compare_digest(bearer.credentials.encode(), request.app.state.key):
        raise HTTPException(401, "Key required", {"WWW-Authenticate": "Bearer"})
'''))
edit("rotate.py",
     ("            now = await deploy(url, now)\n            say(\"the worker runs with the new secret\")\n            deployed", "        await asyncio.sleep(TOKEN_SECONDS)\n        now.cancel()", '''            # TODO step 6: deploy, and say so. Wait TOKEN_SECONDS: a program can use its token for that long. Then
            # orders_auth.last_logins(path, CLIENT)[0] must be older than your deploy, or somebody still uses the old
            # secret: stop with SystemExit. Only then revoke.
            pass
'''))
