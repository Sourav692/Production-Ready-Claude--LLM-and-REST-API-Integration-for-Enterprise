"""Challenge solution: log a customer in with authorization code + PKCE.

Run: uvicorn user_login:app --port 9001
LAB ONLY: /oauth/authorize trusts the `login` parameter instead of asking for a
password, so anyone who can reach it can become any customer."""
import base64
import hashlib
import hmac
import re
import secrets
import time
from urllib.parse import urlencode

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse

from orders_api import app
from orders_auth import GRANTS, PUBLIC_PATHS, OAuthError

# A public client has no secret, because its users could read it.
WEB_CLIENTS = {"resolvedesk-web": "http://127.0.0.1:8000/callback"}
CODE_SECONDS = 60
CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")
app.state.codes = {}  # ponytail: in memory, one process; use a shared store for more


def s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


@app.get("/oauth/authorize")
def authorize(request: Request, client_id: str, redirect_uri: str, state: str,
              code_challenge: str, login: str, response_type: str = "",
              code_challenge_method: str = "plain"):
    # Until this check passes, never redirect: the address may be an attacker's.
    if WEB_CLIENTS.get(client_id) != redirect_uri:
        raise HTTPException(400, "Unknown client or redirect_uri")
    if (response_type != "code" or code_challenge_method != "S256"
            or not CHALLENGE.fullmatch(code_challenge)):
        answer = {"error": "invalid_request", "state": state}
    elif not re.fullmatch(r"cust_\d{3}", login):
        answer = {"error": "access_denied", "state": state}
    else:
        now, codes = time.monotonic(), request.app.state.codes
        for old in [c for c, saved in list(codes.items()) if saved["until"] < now]:
            codes.pop(old, None)
        code = secrets.token_urlsafe(32)
        codes[code] = {"client_id": client_id, "redirect_uri": redirect_uri,
                       "challenge": code_challenge, "customer_id": login,
                       "until": now + CODE_SECONDS}
        answer = {"code": code, "state": state}
    return RedirectResponse(f"{redirect_uri}?{urlencode(answer)}", 302)


def authorization_code(request: Request, form: dict[str, str], basic) -> dict:
    # pop, not get: a code works once, even if this attempt then fails
    saved = request.app.state.codes.pop(form.get("code", ""), None)
    if (saved is None or saved["until"] < time.monotonic()
            or form.get("client_id") != saved["client_id"]
            or form.get("redirect_uri") != saved["redirect_uri"]
            or not hmac.compare_digest(s256(form.get("code_verifier", "")),
                                       saved["challenge"])):
        raise OAuthError(400, "invalid_grant")
    return {"sub": saved["customer_id"], "client_id": saved["client_id"],
            "scope": "orders:read"}


GRANTS["authorization_code"] = authorization_code
PUBLIC_PATHS.add("/oauth/authorize")
