"""Who may pay a refund: our rules for a small one, a person for everything else.

python approvals.py                 what waits for a decision
python approvals.py all             every refund, with its end
python approvals.py approve ID      queue the payment. The worker pays it
python approvals.py decline ID

TENANT says for which shop. Another shop is another file, so its IDs do not exist here."""
import getpass
import json
import sqlite3
import sys
import time

import httpx

import audit
import jobs
from crm_client import CRMClient
from tracing import traceparent

MOST_INR = 1000  # one refund that no person sees
MOST_DAY_INR = 2000  # all such refunds of one customer in 24 hours
DAY = 86_400

# [propose]
PROPOSE = """INSERT INTO refunds (id, key, ticket_id, customer_id, order_id, amount_inr, created, status, decided_by)
SELECT :id, :key, :ticket, :customer, :order, :amount, :now,
       CASE WHEN small THEN 'approved' ELSE 'pending' END, CASE WHEN small THEN 'rules' END
FROM (SELECT :amount <= :most AND :amount + (
        SELECT coalesce(sum(amount_inr), 0) FROM refunds
        WHERE customer_id = :customer AND decided_by = 'rules' AND status <> 'failed' AND created > :now - :day
      ) <= :most_day AS small)
WHERE true ON CONFLICT DO NOTHING"""


def propose(db: sqlite3.Connection, key: str, ticket: str, customer: str, order: str, amount: int,
            now: float | None = None, **about) -> sqlite3.Row:
    """Write the refund down before any money moves. One statement adds up and decides, so two tickets at the same
    moment cannot both take the last rupees of the day. The same key gives the first row again.
    about: which model with which prompt has asked, for the audit log."""
    with db:
        new = db.execute(PROPOSE, {"id": f"apr_{key[:12]}", "key": key, "ticket": ticket, "customer": customer,
                             "order": order, "amount": amount, "now": time.time() if now is None else now,
                             "most": MOST_INR, "most_day": MOST_DAY_INR, "day": DAY}).rowcount == 1
        if new:
            row = find(db, key)
            audit.write(db, ticket, "agent", "refund.proposed", refund=row["id"], order=order, amount_inr=amount, **about)
            audit.write(db, ticket, "rules", f"refund.{row['status']}", refund=row["id"])
    return find(db, key)


def find(db: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM refunds WHERE ? IN (id, key)", (name,)).fetchone()
# [/propose]


# [decide]
def decide(db: sqlite3.Connection, id: str, status: str, who: str) -> sqlite3.Row | None:
    """who comes from a login, never from a request. None: this row does not wait (any more)."""
    now = time.time()
    with db:  # all or nothing: the decision, and the job that pays
        rows = db.execute("UPDATE refunds SET status = ?, decided_by = ?, decided = ? "
                          "WHERE id = ? AND status = 'pending' RETURNING *", (status, f"person:{who}", now, id)).fetchall()
        if rows:
            audit.write(db, rows[0]["ticket_id"], f"person:{who}", f"refund.{status}", refund=id)
        if rows and status == "approved":
            payload = {"ticket_id": rows[0]["ticket_id"], "refund": id}  # an ID, not an amount
            db.execute(jobs.INSERT, (id, "refund", json.dumps(payload), now, now, traceparent()))
    return rows[0] if rows else None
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
        if db.execute("UPDATE refunds SET status = ?, refund_id = ? WHERE id = ? AND status = 'approved'",
                      (status, refund_id, row["id"])).rowcount:  # 0: somebody else was here first, with the same answer
            audit.write(db, row["ticket_id"], "system", f"refund.{status}", refund=row["id"], paid_as=refund_id)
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
