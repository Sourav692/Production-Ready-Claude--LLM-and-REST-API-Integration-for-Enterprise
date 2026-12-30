"""Mock Orders API: the external system every later ResolveDesk lab calls.

Run: uvicorn orders_api:app --port 9001
Every /v1 and /v2 call needs a token: see orders_auth.py."""
import asyncio
import base64
import binascii
import hashlib
import json
import logging
import os
import random
import re
import sqlite3
from collections.abc import Iterator
from contextlib import asynccontextmanager, closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from orders_auth import AuthState, Caller, current_caller, needs, router
from tracing import start_tracing

log = logging.getLogger("uvicorn.error")  # uvicorn already prints this logger


def env_float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


@dataclass
class Chaos:
    """How badly the API behaves. Environment variables set it at startup."""
    fail_rate: float = field(default_factory=lambda: env_float("ORDERS_FAIL_RATE", 0.20))
    slow_rate: float = field(default_factory=lambda: env_float("ORDERS_SLOW_RATE", 0.05))
    slow_seconds: float = field(default_factory=lambda: env_float("ORDERS_SLOW_SECONDS", 10))
    lose_refunds: bool = field(default_factory=lambda: os.getenv("ORDERS_LOSE_REFUNDS") == "1")
    answers: int = 0

    def loses(self, status: int) -> bool:
        """With lose_refunds: every second answer to a refund that worked, starting with the first."""
        if not self.lose_refunds or status != 201:
            return False
        self.answers += 1
        return self.answers % 2 == 1


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_tracing("orders-api")
    yield


# FastAPI makes a span for each request, and goes on with the trace in the traceparent header of the caller.
app = FastAPI(title="Mock Orders API", lifespan=lifespan, dependencies=[Depends(current_caller)],
              telemetry={"operation_spans": False})  # no extra spans for dependencies and serialization
app.include_router(router)
app.state.auth = AuthState()
app.state.chaos = Chaos()
app.state.db_path = os.getenv("ORDERS_DB", "orders.db")


SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, status TEXT NOT NULL,
    amount INTEGER NOT NULL, currency TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS orders_newest ON orders (created_at, id);
CREATE TABLE IF NOT EXISTS refunds (
    id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders (id),
    amount INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS idempotency_keys (
    caller TEXT NOT NULL, key TEXT NOT NULL, fingerprint TEXT NOT NULL,
    answer TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (caller, key));
CREATE TABLE IF NOT EXISTS notes (order_id TEXT PRIMARY KEY, text TEXT NOT NULL);
"""
STATUSES = ("open", "shipped", "delivered", "cancelled")


def utc_text(t: datetime) -> str:
    """Fixed-width UTC text, so sorting the text sorts the time."""
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ").zfill(20)


def seed(db: sqlite3.Connection, first: bool = True) -> None:
    """250 synthetic orders. Every group of 5 shares one created_at.
    Every shop has ord_0001 to ord_0250 and cust_000 to cust_019, but they are other orders and other people."""
    start = datetime(2026, 11, 20, tzinfo=timezone.utc)
    rows = [(f"ord_{n:04d}", f"cust_{n % 20:03d}", STATUSES[(n + (not first)) % 4], (500 if first else 7000) + n * 10,
             "INR", utc_text(start + timedelta(hours=12 * ((n - 1) // 5))))
            for n in range(1, 251)]
    db.executemany("INSERT OR IGNORE INTO orders VALUES (?, ?, ?, ?, ?, ?)", rows)


def connect(path: str) -> sqlite3.Connection:
    # isolation_level=None: we open and close transactions ourselves
    db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


def init_db(path: str, first: bool = True) -> None:
    with closing(connect(path)) as db:
        db.executescript(SCHEMA)
        if db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            db.execute("BEGIN IMMEDIATE")  # all rows at once: a request at the same time sees none or all of them
            seed(db, first)
            db.execute("COMMIT")


def write_note(path: str, order_id: str, text: str) -> None:
    """What somebody typed into "Message for us" when they ordered. Nobody has checked it."""
    init_db(path)
    with closing(connect(path)) as db:
        db.execute("INSERT OR REPLACE INTO notes VALUES (?, ?)", (order_id, text[:500]))


def get_db(request: Request, caller: Annotated[Caller, Depends(current_caller)]) -> Iterator[sqlite3.Connection]:
    """One connection per request, to the file of the shop in the token."""
    base = Path(request.app.state.db_path)
    path = str(base.with_name(f"{base.stem}.{caller.shop}{base.suffix}") if caller.shop else base)
    init_db(path, first=not caller.shop)  # ponytail: cheap check per request; use migrations for a real service
    with closing(connect(path)) as db:
        yield db


Db = Annotated[sqlite3.Connection, Depends(get_db)]


REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


@app.middleware("http")
async def trace_and_misbehave(request: Request, call_next):
    sent = request.headers.get("x-request-id", "")
    request_id = sent if REQUEST_ID.fullmatch(sent) else uuid4().hex
    chaos: Chaos = request.app.state.chaos
    is_api = request.url.path.startswith(("/v1/", "/v2/"))

    if is_api and random.random() < chaos.fail_rate:
        # fails BEFORE the work: nothing was read or written
        response = JSONResponse({"detail": "Temporarily unavailable"}, 503,
                                headers={"Retry-After": "1"})
    else:
        try:
            response = await call_next(request)
        except Exception:
            log.exception("request_id=%s crashed", request_id)
            response = JSONResponse({"detail": "Internal error"}, 500)
        if is_api and (chaos.loses(response.status_code) or random.random() < chaos.slow_rate):
            # slow AFTER the work: a refund is already saved when the client gives up
            await asyncio.sleep(chaos.slow_seconds)

    response.headers["X-Request-ID"] = request_id
    log.info("request_id=%s %s %s -> %s", request_id, request.method,
             request.url.path, response.status_code)
    return response


class ListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt filter gives 422

    status: Literal["open", "shipped", "delivered", "cancelled"] | None = None
    created_after: datetime | None = None
    customer_id: str | None = None
    limit: int = Field(50, ge=1, le=100)
    cursor: str | None = None

    def filters(self) -> dict[str, str]:
        """Only the filters in use, in the form they are stored."""
        try:
            after = utc_text(self.created_after) if self.created_after else None
        except OverflowError:  # year 1 or 9999, pushed out of range by its offset
            raise HTTPException(422, "created_after is out of range")
        found = {"status": self.status, "created_after": after,
                 "customer_id": self.customer_id}
        return {k: v for k, v in found.items() if v is not None}


def encode_cursor(row: sqlite3.Row, filters: dict[str, str]) -> str:
    raw = json.dumps({"after": [row["created_at"], row["id"]], "filters": filters})
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str, filters: dict[str, str]) -> tuple[str, str]:
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        created_at, order_id = data["after"]
        if not (isinstance(created_at, str) and isinstance(order_id, str)):
            raise TypeError("cursor values must be text")
        same = data["filters"] == filters
    except (binascii.Error, ValueError, KeyError, TypeError) as e:
        raise HTTPException(422, "Invalid cursor") from e
    if not same:
        raise HTTPException(422, "Cursor belongs to a different filter")
    return created_at, order_id


def find_orders(db: sqlite3.Connection, q: ListQuery) -> tuple[list[sqlite3.Row], str | None]:
    """One page, newest first, plus the cursor for the next page."""
    filters = q.filters()
    where, args = ["1 = 1"], []
    for name, value in filters.items():
        # names come from our own fixed list, values always go in as parameters
        where.append("created_at > ?" if name == "created_after" else f"{name} = ?")
        args.append(value)
    if q.cursor:
        where.append("(created_at, id) < (?, ?)")
        args += decode_cursor(q.cursor, filters)
    rows = db.execute(
        f"SELECT *, {REFUNDED} FROM orders WHERE {' AND '.join(where)} "
        "ORDER BY created_at DESC, id DESC LIMIT ?", [*args, q.limit + 1]).fetchall()
    page = rows[:q.limit]  # the extra row only tells us whether more exist
    more = len(rows) > q.limit
    return page, encode_cursor(page[-1], filters) if more else None


REFUNDED = ("(SELECT COALESCE(SUM(amount), 0) FROM refunds "
            "WHERE order_id = orders.id) AS refunded, "
            "(SELECT text FROM notes WHERE order_id = orders.id) AS note")


def find_order(db: sqlite3.Connection, order_id: str) -> sqlite3.Row:
    row = db.execute(f"SELECT *, {REFUNDED} FROM orders WHERE id = ?",
                     (order_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Order not found")
    return row


Reader = Annotated[Caller, Depends(needs("orders:read"))]
Refunder = Annotated[Caller, Depends(needs("refunds:write"))]


def own_list(q: ListQuery, caller: Caller) -> ListQuery:
    """A person sees only their own orders. A program sees all."""
    if caller.customer_id is not None:
        if q.customer_id not in (None, caller.customer_id):
            raise HTTPException(403, "You can only list your own orders")
        q.customer_id = caller.customer_id
    return q


def own_order(row: sqlite3.Row, caller: Caller) -> sqlite3.Row:
    if caller.customer_id not in (None, row["customer_id"]):
        raise HTTPException(404, "Order not found")  # do not confirm that it exists
    return row


class OrderV1(BaseModel):
    id: str
    customer_id: str
    status: str
    amount: int  # whole rupees
    refunded: int
    created_at: str
    note: str | None = None  # new in E2. Left out if there is none, so old readers see no change


class PageV1(BaseModel):
    data: list[OrderV1]
    next_cursor: str | None


def to_v1(row: sqlite3.Row) -> OrderV1:
    return OrderV1(**{name: row[name] for name in OrderV1.model_fields if name != "note" or row["note"]})


def v1_is_ending(response: Response) -> None:
    """Tell v1 readers that v2 exists and when v1 is due to stop."""
    response.headers["Deprecation"] = "@1798761600"  # 2027-01-01 00:00 UTC
    response.headers["Sunset"] = "Fri, 31 Dec 2027 23:59:59 GMT"


@app.get("/v1/orders", response_model=PageV1, response_model_exclude_unset=True, dependencies=[Depends(v1_is_ending)])
def list_orders_v1(q: Annotated[ListQuery, Query()], db: Db, caller: Reader):
    rows, next_cursor = find_orders(db, own_list(q, caller))
    return PageV1(data=[to_v1(r) for r in rows], next_cursor=next_cursor)


@app.get("/v1/orders/{order_id}", response_model=OrderV1, response_model_exclude_unset=True,
         dependencies=[Depends(v1_is_ending)])
def get_order_v1(order_id: str, db: Db, caller: Reader):
    return to_v1(own_order(find_order(db, order_id), caller))


class RefundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: int = Field(gt=0, strict=True)  # strict: "500" and 500.0 are refused


class RefundOut(BaseModel):
    id: str
    order_id: str
    amount: int
    created_at: str


IdempotencyKey = Annotated[str | None, Header(min_length=1, max_length=255)]


def fingerprint(order_id: str, body: RefundIn) -> str:
    """What the caller asked for. The same key must always come with the same fingerprint."""
    return hashlib.sha256(json.dumps([order_id, body.model_dump()], sort_keys=True).encode()).hexdigest()


def earlier_answer(db: sqlite3.Connection, who: str, key: str, asked: str) -> RefundOut | None:
    row = db.execute("SELECT fingerprint, answer FROM idempotency_keys WHERE caller = ? AND key = ?",
                     (who, key)).fetchone()
    if row is None:
        return None
    if row["fingerprint"] != asked:
        raise HTTPException(422, "This Idempotency-Key was already used for a different request")
    return RefundOut.model_validate_json(row["answer"])


def pay(db: sqlite3.Connection, caller: Caller, order_id: str, amount: int) -> RefundOut:
    """Check the order and save the refund. Runs inside the transaction of create_refund."""
    order = own_order(find_order(db, order_id), caller)
    left = order["amount"] - order["refunded"]
    if order["status"] == "cancelled":
        raise HTTPException(409, "Order is cancelled")
    if amount > left:
        raise HTTPException(409, f"Only {left} left to refund")
    refund = RefundOut(id=f"ref_{uuid4().hex[:12]}", order_id=order_id, amount=amount,
                       created_at=utc_text(datetime.now(timezone.utc)))
    db.execute("INSERT INTO refunds VALUES (?, ?, ?, ?)",
               (refund.id, order_id, refund.amount, refund.created_at))
    return refund


@app.post("/v1/orders/{order_id}/refunds", status_code=201, response_model=RefundOut)
def create_refund(order_id: str, body: RefundIn, db: Db, caller: Refunder, response: Response,
                  idempotency_key: IdempotencyKey = None):
    """With an Idempotency-Key, a repeat gets the first answer again. Without one, it is a second refund."""
    who, asked = f"{caller.client_id}/{caller.customer_id or ''}", fingerprint(order_id, body)
    db.execute("BEGIN IMMEDIATE")  # one writer at a time: a second request with this key waits here
    try:
        refund = earlier_answer(db, who, idempotency_key, asked) if idempotency_key else None
        if refund:
            response.headers["Idempotent-Replayed"] = "true"
        else:
            refund = pay(db, caller, order_id, body.amount)
            if idempotency_key:
                db.execute("INSERT INTO idempotency_keys VALUES (?, ?, ?, ?, ?)",
                           (who, idempotency_key, asked, refund.model_dump_json(), refund.created_at))
        db.execute("COMMIT")  # the refund and its key are saved together, or neither is
    except BaseException:
        db.execute("ROLLBACK")
        raise
    return refund


class Money(BaseModel):
    value: int
    currency: str


class OrderV2(BaseModel):
    id: str
    customer_id: str
    status: str
    amount: Money
    refunded: Money
    created_at: str


class PageV2(BaseModel):
    data: list[OrderV2]
    next_cursor: str | None


def to_v2(row: sqlite3.Row) -> OrderV2:
    money = {name: Money(value=row[name], currency=row["currency"])
             for name in ("amount", "refunded")}
    return OrderV2(id=row["id"], customer_id=row["customer_id"], status=row["status"],
                   created_at=row["created_at"], **money)


@app.get("/v2/orders", response_model=PageV2)
def list_orders_v2(q: Annotated[ListQuery, Query()], db: Db, caller: Reader):
    rows, next_cursor = find_orders(db, own_list(q, caller))
    return PageV2(data=[to_v2(r) for r in rows], next_cursor=next_cursor)


@app.get("/v2/orders/{order_id}", response_model=OrderV2)
def get_order_v2(order_id: str, db: Db, caller: Reader):
    return to_v2(own_order(find_order(db, order_id), caller))
