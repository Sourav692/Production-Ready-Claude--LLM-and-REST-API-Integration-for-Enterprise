"""What each tenant has spent today, in SQLite, so that the app and the worker see the same sum.

python spend.py            today, by tenant and model
python spend.py 2026-12    one month, by tenant

The money is reserved before the call and corrected after it."""
import os
import re
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

SCHEMA = """CREATE TABLE IF NOT EXISTS spend (
  id INTEGER PRIMARY KEY,
  tenant TEXT NOT NULL,
  day TEXT NOT NULL,                  -- in UTC
  model TEXT NOT NULL,
  dollars REAL NOT NULL,              -- the most it can cost, until it is settled
  settled INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS spend_day ON spend (tenant, day);"""


class OverBudget(Exception):
    """This tenant has no money left for today. Nothing was sent."""


def today() -> str:
    return datetime.now(UTC).date().isoformat()


@contextmanager
def connect(path: str | None = None) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(path or os.getenv("SPEND_DB", "spend.db"), timeout=5)
    try:
        db.executescript(SCHEMA)
        yield db
    finally:
        db.close()


# [reserve]
RESERVE = """INSERT INTO spend (tenant, day, model, dollars)
SELECT :tenant, :day, :model, :most
WHERE (SELECT coalesce(sum(dollars), 0) FROM spend WHERE tenant = :tenant AND day = :day) + :most <= :limit"""


def reserve(db: sqlite3.Connection, tenant: str, model: str, most: float, limit: float) -> int:
    """Take the most that this call can cost, or raise. One statement, so two programs cannot both take the last dollar."""
    with db:
        row = db.execute(RESERVE, {"tenant": tenant, "day": today(), "model": model, "most": most, "limit": limit})
    if row.rowcount == 0:
        raise OverBudget(f"{tenant}: ${most:.4f} more would go over ${limit:.2f} for today")
    return row.lastrowid


def settle(db: sqlite3.Connection, row: int, dollars: float) -> None:
    """Now we know the cost. A row that nobody settles keeps its full amount."""
    with db:
        db.execute("UPDATE spend SET dollars = ?, settled = 1 WHERE id = ?", (dollars, row))
# [/reserve]


def report(db: sqlite3.Connection, day: str) -> list[tuple]:
    return db.execute("""SELECT tenant, model, count(*), sum(dollars), count(*) - sum(settled) FROM spend
                         WHERE day = ? GROUP BY tenant, model ORDER BY tenant, model""", (day,)).fetchall()


# [month]
def month(db: sqlite3.Connection, name: str) -> list[tuple]:
    """tenant, calls, dollars. name is the start of each day in it, such as 2026-12."""
    return db.execute("""SELECT tenant, count(*), sum(dollars) FROM spend WHERE substr(day, 1, 7) = ?
                         GROUP BY tenant ORDER BY tenant""", (name,)).fetchall()
# [/month]


if __name__ == "__main__":
    if sys.argv[2:] or sys.argv[1:] and not re.fullmatch(r"\d{4}-\d{2}", sys.argv[1]):
        sys.exit(__doc__)
    with connect() as db:
        if sys.argv[1:]:
            for tenant, calls, dollars in month(db, sys.argv[1]):
                print(f"{tenant:<12} {calls:>4} calls  ${dollars:.6f}")
            sys.exit()
        print(f"{today()} (UTC)")
        for tenant, model, calls, dollars, unsettled in report(db, today()):
            print(f"{tenant:<12} {model:<20} {calls:>4} calls  ${dollars:.6f}" + (f"  {unsettled} not settled" if unsettled else ""))
