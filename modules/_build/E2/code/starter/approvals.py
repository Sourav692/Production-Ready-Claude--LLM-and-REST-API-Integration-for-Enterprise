"""Who may pay a refund: our rules for a small one, a person for everything else.

python approvals.py                 what waits for a decision
python approvals.py all             every refund, with its end
python approvals.py approve ID      queue the payment. The worker pays it
python approvals.py decline ID"""
import getpass
import json
import sqlite3
import sys
import time

import httpx

import jobs
from crm_client import CRMClient
from tracing import traceparent

MOST_INR = 1000  # one refund that no person sees
MOST_DAY_INR = 2000  # all such refunds of one customer in 24 hours
DAY = 86_400

# [propose]
PROPOSE = ""  # TODO step 2: see propose()


def propose(db: sqlite3.Connection, key: str, ticket: str, customer: str, order: str, amount: int,
            now: float | None = None) -> sqlite3.Row:
    """Write the refund down before any money moves. One statement adds up and decides, so two tickets at the same
    moment cannot both take the last rupees of the day. The same key gives the first row again."""
    # TODO step 2: write PROPOSE above, one INSERT ... SELECT, and execute it here in "with db:".
    # - id is "apr_" and the first 12 characters of the key. created is now, or time.time() if now is None.
    # - The refund is small if amount <= MOST_INR, and amount plus the sum of the last DAY seconds is <= MOST_DAY_INR.
    #   The sum holds the rows of this customer that the rules have approved, without the failed ones.
    # - Small: status 'approved', decided_by 'rules'. Otherwise: 'pending' and NULL.
    # - ON CONFLICT DO NOTHING. SQLite needs a WHERE before it if the rows come from a SELECT.
    return find(db, key)


def find(db: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM refunds WHERE ? IN (id, key)", (name,)).fetchone()
# [/propose]


# [decide]
def decide(db: sqlite3.Connection, id: str, status: str, who: str) -> sqlite3.Row | None:
    """who comes from a login, never from a request. None: this row does not wait (any more)."""
    # TODO step 3: in one "with db:" block
    # - UPDATE the row to the new status, decided_by "person:" and who, decided now. Only if it is still 'pending'.
    #   RETURNING * and fetchall() tell you whether that was so.
    # - If it was, and the status is approved: execute jobs.INSERT with (id, "refund", payload, now, now, traceparent()).
    #   The payload is JSON with ticket_id and refund, which is the ID of the row. No amount.
    return None
# [/decide]


# [pay]
CLEAR_NO = {404, 409, 422}  # about this refund. 401 and 403 are about our login, and can be repaired


async def pay(db: sqlite3.Connection, orders: CRMClient, row: sqlite3.Row) -> sqlite3.Row:
    """Order, amount and key come from the row. The Orders API checks what is left in the moment it pays.
    An exception means: not known. The row stays approved, and to call this again is safe."""
    if row["status"] != "approved":
        raise ValueError(f"{row['id']} is {row['status']}, not approved")
    try:
        refund = await orders.refund(row["order_id"], row["amount_inr"], row["key"])
        status, refund_id = "paid", refund["id"]
    except httpx.HTTPStatusError as e:
        if e.response.status_code not in CLEAR_NO:
            raise
        status, refund_id = "failed", None
    with db:
        db.execute("UPDATE refunds SET status = ?, refund_id = ? WHERE id = ?", (status, refund_id, row["id"]))
    return find(db, row["id"])
# [/pay]


def line(row: sqlite3.Row) -> str:
    """Only IDs and numbers that our code has checked. Never the words of the customer or of Claude."""
    return (f"{row['id']}  {row['ticket_id']:<12} {row['customer_id']}  {row['order_id']}  INR {row['amount_inr']:>6}  "
            f"{row['status']}")


def main(args: list[str]) -> None:
    with jobs.connect() as db:
        match args:
            case [] | ["all"]:
                rows = db.execute("SELECT * FROM refunds WHERE status = 'pending' OR ? ORDER BY created", (len(args),)).fetchall()
                print("\n".join(map(line, rows)) or "Nothing waits.")
            case ["approve" | "decline" as word, id]:
                # The login of this computer. In production: the single sign-on of your colleagues
                row = decide(db, id, {"approve": "approved", "decline": "declined"}[word], getpass.getuser())
                print(line(row) if row else f"{id} does not wait for a decision.")
            case _:
                sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
