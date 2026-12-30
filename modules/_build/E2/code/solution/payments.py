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
    try:
        text = data.decode("utf-8-sig")  # Excel writes three extra bytes at the start. This removes them
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)  # a quoted field may hold a line break
        rows = [(reader.line_num, row) for row in reader]
    except UnicodeDecodeError:
        raise BadFile("the file is not UTF-8") from None
    except csv.Error:
        raise BadFile("the file is not valid CSV") from None
    if reader.fieldnames != FIELDS:
        raise BadFile("the columns are not the ones that we agreed on")
    if len(rows) != promised:
        raise BadFile(f"{len(rows)} rows, but the marker promises {promised}")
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
    if not re.fullmatch("[0-9]{1,9}", row["amount_inr"]):  # int() would also take 1_000 and other digits
        return "amount_inr"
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
        elif versions[row["order_id"]] > 1:  # the file says two things. We do not guess which one is true
            bad.append((line, "contradicts another row", row))
        else:
            good[row["order_id"]] = row
    if len(bad) > len(rows) * MOST_BAD:
        raise BadFile(f"{len(bad)} of {len(rows)} rows are bad, most often: "
                      f"{Counter(reason for _, reason, _ in bad).most_common(1)[0][0]}")
    return list(good.values()), bad
# [/check]


# [import]
def import_file(db: sqlite3.Connection, path: Path) -> str:
    """Load one file, completely or not at all. A second time changes nothing."""
    if not Path(f"{path}.done").exists():
        return "not ready, the .done file is missing"
    data, as_of, promised = open_file(path)
    digest = hashlib.sha256(path.name.encode() + b"\0" + data).hexdigest()  # a quiet day may repeat yesterday's content
    if db.execute("SELECT 1 FROM files WHERE sha256 = ?", (digest,)).fetchone():
        return "seen before"
    rows = read_rows(data, promised)
    good, bad = sort_rows(rows)
    with db:  # one transaction: the rows, the rejects and the checksum, or nothing
        db.execute("INSERT INTO files VALUES (?, ?, ?, ?)", (digest, path.name, str(as_of), len(good)))
        db.executemany("""INSERT INTO payments VALUES (:order_id, :customer_id, :payer, :amount_inr, :status, :as_of)
                          ON CONFLICT (order_id) DO UPDATE SET customer_id = excluded.customer_id, payer = excluded.payer,
                              amount_inr = excluded.amount_inr, status = excluded.status, as_of = excluded.as_of
                          WHERE excluded.as_of >= payments.as_of""",  # an old file must not win over a newer one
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
