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
        s = s[:i] + new + s[s.index(end, i + 1) if end else i + len(start):]
    (OUT / name).write_text(s)


OUT.mkdir(exist_ok=True)
for name in ("crm_client.py", "read_all.py", "load_test.py", "refund.json", "refund_bad.json"):
    shutil.copy(SOL / name, OUT / name)

edit("orders_auth.py",
     ("    if basic is None:\n", "GRANTS: dict", '''    # TODO step 3:
    # - no basic, an unknown client or a wrong secret: raise bad_client
    # - call check_rate before you compare secrets
    # - compare hashes with hmac.compare_digest, against every stored secret
    # - asking for a scope the client does not have: OAuthError(400, "invalid_scope")
    # - return a dictionary with sub, client_id and scope
    raise OAuthError(501, "todo_step_3")


'''),
     ('    """Raise jwt.InvalidTokenError unless', "Bearer = Annotated", '''    """Raise jwt.InvalidTokenError unless every check passes."""
    # TODO step 4: call jwt.decode_complete and check the signature, exp, iss and aud.
    # Require exp, iss, aud, sub, client_id and scope. Check that typ is at+jwt.
    # Then build the Caller. sub == client_id means the program acts for itself.
    raise jwt.InvalidTokenError("TODO step 4")


'''),
     ('    # scope["path"] is the path', "    if request.scope", '''    # TODO step 4: delete the next two lines. They let everybody in.
    everything = frozenset({"orders:read", "refunds:write"})
    return Caller("nobody", None, everything)
'''),
     ("        if scope not in caller.scopes", "        return caller\n",
      "        # TODO step 5: answer 403 with WWW-Authenticate if the scope is missing\n"))
edit("orders_api.py",
     (', dependencies=[Depends(current_caller)])', None, ")  # TODO step 4: lock every route"),
     ("    if caller.customer_id is not None:\n", "    return q\n",
      "    # TODO step 5: if the caller is a person, force q.customer_id to their own ID.\n"
      "    # Answer 403 if they asked for somebody else.\n"),
     ("    if caller.customer_id not in (None, row", "    return row\n",
      "    # TODO step 5: 404 if the caller is a person and this order is not theirs\n"))
edit("token_client.py",
     ("        async with self._lock:\n", "# [/cache]", '''        await self._fetch()  # TODO step 6: only one task may do this at a time
        return self._token
'''),
     ("        response = yield request\n", "\n\n@asynccontextmanager", '''        yield request
        # TODO step 7: on a 401, count it in self.refused, get a new token and
        # send the request once more. Never more than once.
'''))
