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
EDITED = {"app.py", "tenants.py", "gateway.py", "audit.py", "approvals.py", "first_call.py", "spend.py", "share.py"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix in (".py", ".sql") and path.name not in EDITED:
        shutil.copy(path, OUT)

edit("app.py",
     ("    matches = [(shop, place)", "\n\nShop = Annotated", '''    # TODO step 2: compare with the keys of every shop, not only of the first one. app.state.keys is {shop: setting}.
    # Return the Tenant of the shop whose key matches. Compare with all keys, whatever has matched already.
    # The line about the old key says which shop. Write the shop into the span as well: note({"resolvedesk.tenant": ...})
    shop = tenants.FIRST
    everybody = b",".join(request.app.state.keys.values())
    matches = [hmac.compare_digest(given, key) for key in keys_in(everybody)]
    if not any(matches):
        raise HTTPException(401, "Key required", {"WWW-Authenticate": "Bearer"})
    return TENANTS[shop]
'''),
     ("    shop = next((shop for shop, secret", "    if shop is None:", '''    # TODO step 2: the shop is the one whose secret fits. app.state.secrets is {shop: secret}. Nobody's: None
    fits = any(verify(secret, request.headers, body) for secret in request.app.state.secrets.values())
    shop = tenants.FIRST if fits else None
'''),
     ("    key = shop.name, body.customer_id", "\n", "    key = (body.question,)  # TODO step 3: what else changes the answer?"))

edit("tenants.py",
     ("        if self.zero_retention and model", "\n\nTENANTS = {", '''        # TODO step 5: a shop with zero_retention does not allow a model in KEPT_30_DAYS. Reason: "keeps data for 30 days"
        return None

'''),
     ("    path = Path(base)", "# [/setting]", '''    return base  # TODO step 3: a file for each shop. Take the name from TENANTS, so that an unknown shop is a KeyError
'''))

edit("gateway.py",
     ("        mine = copy.copy(self)", "    # [/shop]", '''        # TODO step 3: copy.copy(self) gives a second gateway with the same client and the same breakers. Give it the tenant.
        # Its messages must be the copy too, or the calls go through the old one.
        return self
'''),
     ('        if self.tenant.geo != "global" and provider_of(model)', "        row = spend.reserve", '''        # TODO step 5: if this shop wants a geo other than "global", and the model is a Claude model, put it into the body
        # as inference_geo. Before the reservation, because it changes the price. Do not change the dict of the caller.
'''))

edit("first_call.py",
     ("    return (full_price_tokens * per_input", "\n", '''    # TODO step 5: with geo "us", everything costs US_ONLY times as much
    return (full_price_tokens * per_input + output_tokens * per_output) / 1_000_000'''))

edit("audit.py",
     ("CREATE TRIGGER IF NOT EXISTS audit_no_update", '"""\n\n\n# [write]', '''-- TODO step 4: two triggers, BEFORE UPDATE and BEFORE DELETE. Each one: SELECT RAISE(ABORT, 'the audit log is append-only')
'''),
     ("    last = db.execute(", "# [/write]", '''    # TODO step 4: add one row.
    # - at is now in UTC, for example datetime.now(UTC).isoformat(timespec="seconds"). facts is JSON with sorted keys.
    # - hash is chained(hash of the newest row, at, ticket, actor, event, facts). The first row takes db.tenant instead.
'''),
     ('    before, number = db.tenant, 0\n', "# [/read]", '''    # TODO step 4: go through all rows by id and compute every hash again. Return at the first one that does not fit:
    # (number, before, id of this row). If all fit: (number, last hash, None).
    return 0, db.tenant, None
'''))

edit("approvals.py",
     ("        if new:\n            row = find(db, key)", "    return find(db, key)", '''        # TODO step 4: if the row is new, write two entries: "agent" with "refund.proposed", and "rules" with
        # "refund." and the status. Facts: refund (the ID), and for the first one also order, amount_inr and **about.
'''),
     ("        if rows:\n            audit.write", "        if rows and status", '''        # TODO step 4: if a row was decided, write who (as "person:NAME") and "refund." with the status. Fact: refund
'''),
     ('        if db.execute("UPDATE refunds SET status = ?, refund_id = ?', "    return find(db, row[\"id\"])", '''        db.execute("UPDATE refunds SET status = ?, refund_id = ? WHERE id = ? AND status = 'approved'",
                   (status, refund_id, row["id"]))
        # TODO step 4: if this has changed a row, write "system" and "refund." with the status. Facts: refund, paid_as
'''))

edit("spend.py",
     ('    return db.execute("""SELECT tenant, count(*), sum(dollars)', "# [/month]", '''    # TODO step 6: one SELECT with GROUP BY tenant, sorted by tenant. The first 7 characters of day are the month.
    return []
'''))

edit("share.py",
     ("class Share:", "# [/share]", '''class Share:
    """Challenge: at most `most` places for each shop. This version lets everybody in."""

    def __init__(self, most: int = MOST):
        self.most = most

    @contextmanager
    def __call__(self, shop: str) -> Iterator[None]:
        yield
'''))
