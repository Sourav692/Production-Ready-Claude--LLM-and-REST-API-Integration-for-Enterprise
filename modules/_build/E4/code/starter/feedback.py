"""What happened to the labels after the release. Colleagues correct them, and each correction can become a test ticket.

python feedback.py                                      each version, for all shops
python feedback.py correct evt_ticket_7 priority=1      a person knows better. Several name=value are possible
python feedback.py export                               corrected tickets as lines for golden.jsonl

correct and export work for one shop. TENANT says which one."""
import json
import re
import sys
import time
from collections import Counter

import jobs
from prompts import Prompt, Triage
from redact import Redactor
from tenants import TENANTS

LABELS = ("category", "priority", "needs_human")
SCHEMA = """CREATE TABLE IF NOT EXISTS labels (
  event_id TEXT NOT NULL,
  shadow INTEGER NOT NULL,      -- 1: nobody has seen this answer
  version TEXT NOT NULL,
  fingerprint TEXT NOT NULL,
  got TEXT NOT NULL,            -- the labels. No summary and no words of the customer
  corrected TEXT,               -- the labels of a person. NULL: nobody has complained, which is no proof
  at REAL NOT NULL,
  PRIMARY KEY (event_id, shadow)
);"""


# [keep]
def keep(db: jobs.ShopDB, event_id: str, prompt: Prompt, labels: Triage, shadow: bool = False) -> None:
    got = {name: value for name, value in labels.model_dump(mode="json").items() if name in LABELS}
    db.execute(SCHEMA)
    with db:  # a repeated job replaces its row
        db.execute("INSERT OR REPLACE INTO labels VALUES (?, ?, ?, ?, ?, NULL, ?)",
                   (event_id, shadow, prompt.version, prompt.fingerprint, json.dumps(got), time.time()))
# [/keep]


def has(db: jobs.ShopDB, event_id: str) -> bool:
    """Has this ticket got its live answer, and no shadow answer yet?"""
    db.execute(SCHEMA)
    return [row["shadow"] for row in db.execute("SELECT shadow FROM labels WHERE event_id = ?", (event_id,))] == [0]


def correct(db: jobs.ShopDB, event_id: str, changes: dict) -> dict:
    row = db.execute("SELECT got, corrected FROM labels WHERE event_id = ? AND NOT shadow", (event_id,)).fetchone()
    if row is None:
        sys.exit(f"No labels for {event_id}")
    if changes.keys() - set(LABELS):
        sys.exit(f"Only {', '.join(LABELS)}")
    right = json.loads(row["corrected"] or row["got"]) | changes
    Triage.model_validate({"order_id": None, "summary": ""} | right)  # a typing error must not get into the test set
    with db:
        db.execute("UPDATE labels SET corrected = ? WHERE event_id = ?", (json.dumps(right), event_id))  # shadow row too
    return right


# [counts]
def counts() -> dict[tuple[str, bool], Counter]:
    """(version, shadow) -> tickets, wrong (a person has changed a label), missed (needed a person and got none)
    and differs (the shadow and the live answer are not the same)."""
    found = {}
    for shop in TENANTS:
        with jobs.connect(tenant=shop) as db:
            db.execute(SCHEMA)
            live = {}
            for row in db.execute("SELECT * FROM labels ORDER BY shadow"):
                got, right = json.loads(row["got"]), json.loads(row["corrected"] or row["got"])
                live.setdefault(row["event_id"], got)
                found.setdefault((row["version"], bool(row["shadow"])), Counter()).update(
                    tickets=1, wrong=got != right, missed=right["needs_human"] and not got["needs_human"],
                    differs=got != live[row["event_id"]])
    return found
# [/counts]


# [export]
def export(db: jobs.ShopDB) -> list[dict]:
    """The text comes from the job, which is deleted after 30 days, and personal data becomes a placeholder.
    A person still reads each line before it goes into golden.jsonl."""
    db.execute(SCHEMA)
    rows = db.execute("SELECT l.event_id, l.corrected, j.payload FROM labels l JOIN jobs j USING (event_id) "
                      "WHERE l.corrected <> l.got AND NOT l.shadow ORDER BY l.at").fetchall()
    return [{"id": row["event_id"], "text": Redactor().redact(json.loads(row["payload"])["text"]), "language": "?",
             **json.loads(row["corrected"]), "source": "mistake"} for row in rows]
# [/export]


def main(args: list[str]) -> None:
    match args:
        case []:
            for (version, shadow), c in sorted(counts().items()):
                print(f"triage@{version}{' shadow' if shadow else '':<8} tickets {c['tickets']:>4}   corrected {c['wrong']:>3}   "
                      f"missed people {c['missed']:>2}" + (f"   not like the live answer {c['differs']}" if shadow else ""))
        case ["correct", event_id, *changes] if changes and all(re.fullmatch(r"\w+=\w+", c) for c in changes):
            pairs = dict(c.split("=") for c in changes)
            with jobs.connect() as db:
                print(correct(db, event_id, {k: v if k == "category" else json.loads(v) for k, v in pairs.items()}))
        case ["export"]:
            with jobs.connect() as db:
                for line in export(db):
                    print(json.dumps(line, ensure_ascii=False))
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
