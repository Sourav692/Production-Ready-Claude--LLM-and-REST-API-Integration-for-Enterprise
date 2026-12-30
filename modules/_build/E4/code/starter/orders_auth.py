"""Login for the mock Orders API: OAuth 2.0 client credentials and JWT checks.

Register a program:   python orders_auth.py add resolvedesk orders:read refunds:write
For another shop:     python orders_auth.py add resolvedesk@second_shop orders:read
Drop its old secrets: python orders_auth.py revoke-old resolvedesk
Is an old one in use? python orders_auth.py secrets resolvedesk"""
# [setup]
import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
import sys
import time
from collections import deque
from collections.abc import Callable, Iterable
from contextlib import closing
from dataclasses import dataclass, field
from threading import Lock
from typing import Annotated
from urllib.parse import parse_qsl, unquote_plus
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import (HTTPAuthorizationCredentials, HTTPBasic,
                              HTTPBasicCredentials, HTTPBearer)

log = logging.getLogger("uvicorn.error")
ISSUER = "http://127.0.0.1:9001"
AUDIENCE = "orders-api"
PUBLIC_PATHS = {"/oauth/token"}  # everything else needs a token
WINDOW = 10  # seconds, for the token endpoint's rate limit


@dataclass
class AuthState:
    """Environment variables set it at startup. repr=False keeps the key out of logs."""
    signing_key: bytes = field(repr=False, default_factory=lambda: (
        os.getenv("ORDERS_SIGNING_KEY", "").encode() or secrets.token_bytes(32)))
    token_seconds: int = field(
        default_factory=lambda: int(os.getenv("ORDERS_TOKEN_SECONDS", "60")))
    token_limit: int = field(
        default_factory=lambda: int(os.getenv("ORDERS_TOKEN_LIMIT", "10")))
    calls: dict[str, deque] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock)
# [/setup]


# [clients]
def clients_db(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("CREATE TABLE IF NOT EXISTS clients (client_id TEXT NOT NULL, "
               "secret_hash TEXT NOT NULL, scopes TEXT NOT NULL, last_login REAL)")
    if "last_login" not in [column[1] for column in db.execute("PRAGMA table_info(clients)")]:  # a database from F2
        db.execute("ALTER TABLE clients ADD COLUMN last_login REAL")
    return db


def hashed(secret: str) -> str:
    """A fast hash is fine for a long random secret. It is not fine for passwords."""
    return hashlib.sha256(secret.encode()).hexdigest()


def add_client(path: str, client_id: str, scopes: Iterable[str]) -> str:
    """Return a new secret. Older secrets of this client keep working."""
    if client_id.startswith("cust_"):
        raise ValueError("cust_ names belong to customers")  # see read_token
    if not re.fullmatch(r"[\w-]+(@[a-z][a-z_]*)?", client_id):
        raise ValueError("the name of a program, and perhaps @ and a shop")  # the shop becomes part of a file name
    secret = secrets.token_urlsafe(32)
    with closing(clients_db(path)) as db:
        db.execute("INSERT INTO clients (client_id, secret_hash, scopes) VALUES (?, ?, ?)",
                   (client_id, hashed(secret), " ".join(scopes)))
    return secret


def revoke_old(path: str, client_id: str) -> int:
    """Keep only the newest secret."""
    with closing(clients_db(path)) as db:
        return db.execute(
            "DELETE FROM clients WHERE client_id = ? AND rowid < "
            "(SELECT MAX(rowid) FROM clients WHERE client_id = ?)",
            (client_id, client_id)).rowcount


def find_secrets(path: str, client_id: str) -> list[tuple[str, str]]:
    with closing(clients_db(path)) as db:
        return db.execute("SELECT secret_hash, scopes FROM clients WHERE client_id = ?",
                          (client_id,)).fetchall()


def last_logins(path: str, client_id: str) -> list[float | None]:
    """When each secret was used last, the oldest secret first. The answer to "may I revoke the old one?"."""
    with closing(clients_db(path)) as db:
        return [when for (when,) in db.execute("SELECT last_login FROM clients WHERE client_id = ? ORDER BY rowid",
                                               (client_id,))]
# [/clients]


# [grant]
class OAuthError(Exception):
    def __init__(self, status: int, error: str, headers: dict[str, str] | None = None):
        super().__init__(error)
        self.status, self.error, self.headers = status, error, headers


def check_rate(state: AuthState, client_id: str) -> None:
    now = time.monotonic()
    with state.lock:  # FastAPI runs these functions in several threads
        calls = state.calls.setdefault(client_id, deque())
        while calls and calls[0] <= now - WINDOW:
            calls.popleft()
        if len(calls) >= state.token_limit:
            wait = int(calls[0] + WINDOW - now) + 1
            raise OAuthError(429, "too_many_requests", {"Retry-After": str(wait)})
        calls.append(now)


def client_credentials(request: Request, form: dict[str, str],
                       basic: HTTPBasicCredentials | None) -> dict:
    """A program proves who it is with its own ID and secret."""
    bad_client = OAuthError(401, "invalid_client", {"WWW-Authenticate": "Basic"})
    if basic is None:
        raise bad_client
    client_id, secret = unquote_plus(basic.username), unquote_plus(basic.password)
    known = find_secrets(request.app.state.db_path, client_id)
    if not known:
        raise bad_client
    check_rate(request.app.state.auth, client_id)  # before the check: slows guessing
    for secret_hash, scopes in known:
        if hmac.compare_digest(secret_hash, hashed(secret)):
            allowed = set(scopes.split())
            with closing(clients_db(request.app.state.db_path)) as db:
                db.execute("UPDATE clients SET last_login = ? WHERE secret_hash = ?", (time.time(), secret_hash))
            break
    else:
        raise bad_client
    wanted = set(form.get("scope", "").split()) or allowed
    if not wanted <= allowed:
        raise OAuthError(400, "invalid_scope")
    return {"sub": client_id, "client_id": client_id, "scope": " ".join(sorted(wanted))}


GRANTS: dict[str | None, Callable[..., dict]] = {"client_credentials": client_credentials}
# [/grant]


# [endpoint]
router = APIRouter()


def make_token(state: AuthState, claims: dict) -> str:
    now = int(time.time())
    return jwt.encode(
        {**claims, "iss": ISSUER, "aud": AUDIENCE, "iat": now,
         "exp": now + state.token_seconds, "jti": uuid4().hex},
        state.signing_key, algorithm="HS256", headers={"typ": "at+jwt"})


async def form_pairs(request: Request) -> list[tuple[str, str]]:
    return parse_qsl((await request.body()).decode("utf-8", "replace"))


@router.post("/oauth/token")
def token(request: Request, pairs: Annotated[list, Depends(form_pairs)],
          basic: Annotated[HTTPBasicCredentials | None,
                           Depends(HTTPBasic(auto_error=False))]):
    form, state = dict(pairs), request.app.state.auth
    try:
        if len(form) != len(pairs):  # the same field twice
            raise OAuthError(400, "invalid_request")
        grant = GRANTS.get(form.get("grant_type"))
        if grant is None:
            raise OAuthError(400, "unsupported_grant_type")
        claims = grant(request, form, basic)
    except OAuthError as e:
        log.info("no token given: %s", e.error)
        return JSONResponse({"error": e.error}, e.status, headers=e.headers)
    return JSONResponse(
        {"access_token": make_token(state, claims), "token_type": "Bearer",
         "expires_in": state.token_seconds, "scope": claims["scope"]},
        headers={"Cache-Control": "no-store"})
# [/endpoint]


# [verify]
@dataclass(frozen=True)
class Caller:
    client_id: str           # the program
    customer_id: str | None  # the person it acts for, or None for the program itself
    scopes: frozenset[str]

    @property
    def shop(self) -> str:
        """The part behind the @ in the name of the program. The token is signed, so nobody can change it."""
        return self.client_id.partition("@")[2]


def read_token(state: AuthState, text: str) -> Caller:
    """Raise jwt.InvalidTokenError unless every check passes."""
    found = jwt.decode_complete(
        text, state.signing_key,
        algorithms=["HS256"],  # our choice, never the token's
        issuer=ISSUER, audience=AUDIENCE,
        options={"require": ["exp", "iss", "aud", "sub", "client_id", "scope"]})
    if found["header"].get("typ") != "at+jwt":
        raise jwt.InvalidTokenError("not an access token")
    claims = found["payload"]
    is_program = claims["sub"] == claims["client_id"]
    return Caller(client_id=claims["client_id"],
                  customer_id=None if is_program else claims["sub"],
                  scopes=frozenset(claims["scope"].split()))


Bearer = Annotated[HTTPAuthorizationCredentials | None,
                   Depends(HTTPBearer(auto_error=False))]


def current_caller(request: Request, bearer: Bearer) -> Caller | None:
    # scope["path"] is the path the router uses
    if request.scope["path"] in PUBLIC_PATHS:
        return None
    if bearer is None:
        raise HTTPException(401, "Token required", {"WWW-Authenticate": "Bearer"})
    try:
        return read_token(request.app.state.auth, bearer.credentials)
    except jwt.InvalidTokenError as e:
        log.info("token refused: %s", type(e).__name__)  # the reason, never the token
        raise HTTPException(401, "Invalid token", {
            "WWW-Authenticate": 'Bearer error="invalid_token"'}) from e
# [/verify]


# [scope]
def needs(scope: str) -> Callable[..., Caller]:
    def check(caller: Annotated[Caller, Depends(current_caller)]) -> Caller:
        if scope not in caller.scopes:
            raise HTTPException(403, f"This token lacks {scope}", {
                "WWW-Authenticate": f'Bearer error="insufficient_scope", scope="{scope}"'})
        return caller
    return check
# [/scope]


# [cli]
if __name__ == "__main__":
    db_path = os.getenv("ORDERS_DB", "orders.db")
    match sys.argv[1:]:
        case ["add", client, *granted] if granted:
            print(f"ORDERS_CLIENT_ID={client}")
            print(f"ORDERS_CLIENT_SECRET={add_client(db_path, client, granted)}")
            print("Copy the secret now. Only its hash was saved.")
        case ["secrets", client]:
            for number, when in enumerate(last_logins(db_path, client), 1):
                print(f"secret {number}: " + (f"last login {time.time() - when:.0f} s ago" if when else "never used"))
        case ["revoke-old", client]:
            print(f"Removed {revoke_old(db_path, client)} old secret(s) of {client}")
        case _:
            sys.exit(__doc__)
# [/cli]
