"""The payment file of the bank. It arrives every night, as payments_2026-12-28.csv, for payments until that day.

python payments.py load inbox   load every finished file that we do not have yet
python payments.py              what we have, how old it is, and what was set aside

A file is finished when a second one lies next to it, payments_2026-12-28.csv.done. It holds the number of rows."""
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

FIELDS = ["order_id", "customer_id", "payer", "amount_inr", "status"]
STATUS = {"received", "pending", "returned"}
MAX_BYTES = 50_000_000
MOST_BAD = 0.25  # more bad rows than this, and we no longer believe the rest of the file
LATE = 2  # days. Yesterday's file is normal, and after midnight the new one may still be on its way

SCHEMA = """
CREATE TABLE IF NOT EXISTS payments (
  order_id    TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL,
  payer       TEXT NOT NULL,
  amount_inr  INTEGER NOT NULL,
  status      TEXT NOT NULL,
  as_of       TEXT NOT NULL                -- the day of the file, not the day when we loaded it
);
CREATE TABLE IF NOT EXISTS files (
  sha256 TEXT PRIMARY KEY,                 -- name and content. The same file cannot be loaded twice
  name   TEXT NOT NULL,
  as_of  TEXT NOT NULL,
  loaded INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS rejects (        -- holds personal data. Delete it when somebody has looked at it
  sha256 TEXT NOT NULL,
  line   INTEGER NOT NULL,
  reason TEXT NOT NULL,
  row    TEXT NOT NULL
);
"""


class BadFile(Exception):
    """Nothing of this file was loaded. The message holds no data of a customer."""


@contextmanager
def connect(path: str | None = None) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(path or os.getenv("PAYMENTS_DB", "payments.db"), timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        yield db
    finally:
        db.close()


def today() -> date:
    return datetime.now(UTC).date()


# [open]
def open_file(path: Path) -> tuple[bytes, date, int]:
    """The bytes, the day and the promised number of rows. Look at the marker first, and at the file afterwards."""
    named = re.fullmatch(r"payments_([0-9]{4}-[0-9]{2}-[0-9]{2})\.csv", path.name)
    promised = Path(f"{path}.done").read_text(encoding="ascii", errors="replace").strip()
    try:
        as_of = date.fromisoformat(named[1])
    except (TypeError, ValueError):
        raise BadFile("the name has no valid date") from None
    if as_of > today():
        raise BadFile("the file is from the future")
    if not re.fullmatch("[0-9]{1,9}", promised):
        raise BadFile("the marker does not hold a number of rows")
    if path.stat().st_size > MAX_BYTES:
        raise BadFile("the file is too large")
    return path.read_bytes(), as_of, int(promised)
# [/open]


# [read]
def read_rows(data: bytes, promised: int) -> list[tuple[int, dict]]:
    """Every row with its line number. Here, a problem means that we cannot trust any row."""
    # TODO step 4: decode as "utf-8-sig". Read the text with csv.DictReader through io.StringIO(text, newline=""), with
    # strict=True. rows gets one pair for each row: (reader.line_num, row).
    # A UnicodeDecodeError and a csv.Error become a BadFile.
    raise BadFile("read_rows is not written yet")
    reader, rows = csv.DictReader([]), []
    if reader.fieldnames != FIELDS:
        raise BadFile("the columns are not the ones that we agreed on")
    # TODO step 4: compare the number of rows with the promised one
    return rows
# [/read]


# [check]
def problem_of(row: dict) -> str | None:
    if None in row or None in row.values():
        return "wrong number of fields"
    if not re.fullmatch("ord_[0-9]{4}", row["order_id"]):
        return "order_id"
    if not re.fullmatch("cust_[0-9]{3}", row["customer_id"]):
        return "customer_id"
    # TODO step 4: amount_inr must be one to nine digits from 0 to 9
    if row["status"] not in STATUS:
        return "status"
    return None


def sort_rows(rows: list[tuple[int, dict]]) -> tuple[list[dict], list[tuple[int, str, dict]]]:
    """Good rows, each once, and bad rows with their line and the reason."""
    good, bad = {}, []
    versions = Counter(order for order, _ in {(row.get("order_id"), json.dumps(row, default=str)) for _, row in rows})
    for line, row in rows:
        if reason := problem_of(row):
            bad.append((line, reason, row))
        # TODO step 4: if versions says that this order has more than one version, set the row aside
        else:
            good[row["order_id"]] = row
    # TODO step 4: if more than MOST_BAD of all rows are bad, raise a BadFile
    return list(good.values()), bad
# [/check]


# [import]
def import_file(db: sqlite3.Connection, path: Path) -> str:
    """Load one file, completely or not at all. A second time changes nothing."""
    # TODO step 5: if there is no .done file, return that the file is not ready
    data, as_of, promised = open_file(path)
    digest = hashlib.sha256(path.name.encode() + b"\0" + data).hexdigest()  # a quiet day may repeat yesterday's content
    # TODO step 5: if files has this checksum, return "seen before"
    rows = read_rows(data, promised)
    good, bad = sort_rows(rows)
    # TODO step 5: this must be one transaction
    if True:
        db.execute("INSERT INTO files VALUES (?, ?, ?, ?)", (digest, path.name, str(as_of), len(good)))
        db.executemany("""INSERT INTO payments VALUES (:order_id, :customer_id, :payer, :amount_inr, :status, :as_of)
                          ON CONFLICT (order_id) DO UPDATE SET customer_id = excluded.customer_id, payer = excluded.payer,
                              amount_inr = excluded.amount_inr, status = excluded.status, as_of = excluded.as_of""",  # TODO step 5: an old file must not win over a newer one
                       ({**row, "amount_inr": int(row["amount_inr"]), "as_of": str(as_of)} for row in good))
        db.executemany("INSERT INTO rejects VALUES (?, ?, ?, ?)",
                       ((digest, line, reason, json.dumps(row, ensure_ascii=False, default=str)) for line, reason, row in bad))
    return f"loaded {len(good)}, repeated {len(rows) - len(good) - len(bad)}, set aside {len(bad)}"
# [/import]


# [find]
def newest(db: sqlite3.Connection) -> date | None:
    day = db.execute("SELECT max(as_of) FROM files").fetchone()[0]
    return day and date.fromisoformat(day)


def find(db: sqlite3.Connection, customer_id: str, order_id: str) -> dict | None:
    """The payment for an order of this customer. Without the customer, everybody could ask for every order."""
    row = db.execute("SELECT status, amount_inr FROM payments WHERE order_id = ? AND customer_id = ?",
                     (order_id, customer_id)).fetchone()
    return row and dict(row)
# [/find]


def load(db: sqlite3.Connection, inbox: Path) -> bool:
    """Every file, the oldest first. A bad one does not stop the others."""
    fine = True
    for path in sorted(inbox.glob("*.csv")):
        try:
            result = import_file(db, path)
        except BadFile as e:
            fine, result = False, f"NOT LOADED: {e}"
        print(f"{path.name}: {result}")
    return fine


def show(db: sqlite3.Connection) -> None:
    day = newest(db)
    if day is None:
        sys.exit("No file has been loaded yet.")
    print(f"{db.execute('SELECT count(*) FROM payments').fetchone()[0]} payments, as of {day}, age in days: {(today() - day).days}")
    for row in db.execute("SELECT name, line, reason FROM rejects JOIN files USING (sha256) ORDER BY as_of, line"):
        print(f"set aside: {row['name']} line {row['line']}: {row['reason']}")


if __name__ == "__main__":
    with connect() as db:
        match sys.argv[1:]:
            case ["load", inbox]:
                sys.exit(0 if load(db, Path(inbox)) else 1)  # a scheduler sees the 1 and calls a person
            case []:
                show(db)
            case _:
                sys.exit(__doc__)
