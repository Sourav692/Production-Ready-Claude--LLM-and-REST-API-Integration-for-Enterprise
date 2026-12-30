"""The audit log of one shop: who asked, what the agent proposed, who decided, what happened. We only ever add to it.

python audit.py ticket_911     the whole story of one ticket. The ID of a refund, such as apr_0123456789ab, works too
python audit.py check          has somebody changed an entry?

TENANT says which shop. The log is in the same file as the jobs and the refunds, so that both are saved together."""
import hashlib
import json
import sqlite3
import sys
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit (
  id        INTEGER PRIMARY KEY,
  at        TEXT NOT NULL,       -- in UTC
  ticket_id TEXT NOT NULL,
  actor     TEXT NOT NULL,       -- customer:cust_001, agent, rules, person:NAME or system
  event     TEXT NOT NULL,
  facts     TEXT NOT NULL,       -- JSON with IDs, numbers and versions. Never the words of a person or a model
  hash      TEXT NOT NULL        -- of this entry and the hash before it
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'the audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'the audit log is append-only'); END;
"""


# [write]
def chained(before: str, *entry: str) -> str:
    return hashlib.sha256(json.dumps([before, *entry]).encode()).hexdigest()


def write(db: sqlite3.Connection, ticket: str, actor: str, event: str, **facts) -> None:
    """Call it after the change, in the same transaction: both are saved, or neither is."""
    if not db.in_transaction:
        raise RuntimeError("write to the audit log in the transaction of the change")
    last = db.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
    entry = (datetime.now(UTC).isoformat(timespec="seconds"), ticket, actor, event, json.dumps(facts, sort_keys=True))
    db.execute("INSERT INTO audit (at, ticket_id, actor, event, facts, hash) VALUES (?, ?, ?, ?, ?, ?)",
               (*entry, chained(last["hash"] if last else db.tenant, *entry)))
# [/write]


# [read]
def story(db: sqlite3.Connection, name: str) -> list[sqlite3.Row]:
    """name: a ticket, or a refund of the ticket."""
    return db.execute("""SELECT * FROM audit WHERE ticket_id = :name OR ticket_id IN (
                             SELECT ticket_id FROM audit WHERE json_extract(facts, '$.refund') = :name)
                         ORDER BY id""", {"name": name}).fetchall()


def check(db: sqlite3.Connection) -> tuple[int, str, int | None]:
    """The number of entries, the last hash, and the first entry that does not fit to the one before it."""
    before, number = db.tenant, 0
    for number, row in enumerate(db.execute("SELECT * FROM audit ORDER BY id"), 1):
        if chained(before, row["at"], row["ticket_id"], row["actor"], row["event"], row["facts"]) != row["hash"]:
            return number, before, row["id"]
        before = row["hash"]
    return number, before, None
# [/read]


def main(args: list[str]) -> None:
    import jobs  # here, because jobs.py needs the SCHEMA above
    with jobs.connect() as db:
        match args:
            case ["check"]:
                number, last, broken = check(db)
                if broken:
                    sys.exit(f"{db.tenant}: entry {broken} was changed, or an entry before it is missing")
                print(f"{db.tenant}: {number} entries fit together. Last hash: {last[:16]}")
            case [name] if rows := story(db, name):
                for row in rows:
                    facts = " ".join(f"{name}={value}" for name, value in json.loads(row["facts"]).items())
                    print(f"{row['at'][:19]}  {row['actor']:<18} {row['event']:<16} {facts}")
            case [name]:
                sys.exit(f"{db.tenant} has no entry about {name}")
            case _:
                sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
