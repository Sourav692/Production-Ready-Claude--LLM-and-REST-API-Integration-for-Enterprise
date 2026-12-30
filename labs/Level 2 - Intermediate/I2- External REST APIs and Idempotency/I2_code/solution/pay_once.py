"""Challenge: pay once through an API that does not know idempotency keys."""
import sqlite3

import httpx

SCHEMA = """CREATE TABLE IF NOT EXISTS payments (
    reference TEXT PRIMARY KEY, amount INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('new', 'pending', 'paid', 'refused')))"""


class NeedsPerson(Exception):
    """We cannot find out whether the money was sent. Nobody may send it again automatically."""


def set_status(db: sqlite3.Connection, reference: str, old: str, new: str) -> bool:
    """True for exactly one caller, even if several try at the same time."""
    with db:
        return db.execute("UPDATE payments SET status = ? WHERE reference = ? AND status = ?",
                          (new, reference, old)).rowcount == 1


async def arrived(bank: httpx.AsyncClient, reference: str, amount: int) -> bool:
    try:
        r = await bank.get("/payments", params={"reference": reference})
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise NeedsPerson(f"{reference}: the bank cannot be asked") from e
    found = r.json()
    if len(found) > 1 or any(payment["amount"] != amount for payment in found):
        raise NeedsPerson(f"{reference}: the bank shows something else")
    return bool(found)


async def pay_once(db: sqlite3.Connection, bank: httpx.AsyncClient, reference: str, amount: int) -> str:
    """Return "paid" or "refused", or raise NeedsPerson. Never sends a second time."""
    db.execute(SCHEMA)
    with db:
        db.execute("INSERT OR IGNORE INTO payments VALUES (?, ?, 'new')", (reference, amount))
    saved, status = db.execute("SELECT amount, status FROM payments WHERE reference = ?", (reference,)).fetchone()
    if saved != amount:
        raise ValueError(f"{reference} was saved with the amount {saved}")
    if status in ("paid", "refused"):
        return status
    if status == "new" and set_status(db, reference, "new", "pending"):  # on disk before the money moves
        try:
            r = await bank.post("/payments", json={"reference": reference, "amount": amount})
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            if e.response.status_code < 500 and e.response.status_code != 429:  # a clear no
                set_status(db, reference, "pending", "refused")
                return "refused"
        except httpx.TransportError:
            pass  # no answer: look below
        else:
            set_status(db, reference, "pending", "paid")
            return "paid"
    # Pending: sent by us or by an earlier run, and nobody knows how it ended. So ask, and do not send.
    if await arrived(bank, reference, amount):
        set_status(db, reference, "pending", "paid")
        return "paid"
    raise NeedsPerson(f"{reference}: sent, but the bank does not show it")
