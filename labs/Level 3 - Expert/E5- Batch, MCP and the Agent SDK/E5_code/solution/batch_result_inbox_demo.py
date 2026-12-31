import json
import sqlite3

def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS inbox (batch TEXT, item TEXT, payload TEXT, PRIMARY KEY(batch,item))")

def ingest(db, batch, expected, item, status, result):
    if item not in expected or status not in {"succeeded","errored","expired","canceled"}:
        raise ValueError("unexpected result")
    payload = json.dumps([status,result],sort_keys=True,separators=(",",":"))
    with db:
        cursor = db.execute("INSERT OR IGNORE INTO inbox VALUES (?,?,?)",(batch,item,payload))
        if cursor.rowcount == 1:
            return "inserted"
        old = db.execute("SELECT payload FROM inbox WHERE batch=? AND item=?",(batch,item)).fetchone()[0]
        if old != payload:
            raise ValueError("conflict")
        return "replay"

def missing(db,batch,expected):
    seen = {row[0] for row in db.execute("SELECT item FROM inbox WHERE batch=?",(batch,))}
    return sorted(expected-seen)

if __name__ == "__main__":
    db = sqlite3.connect(":memory:")
    init(db)
    expected = {"a","b"}
    print(ingest(db,"batch-1",expected,"a","succeeded",{"label":"order"}))
    print(ingest(db,"batch-1",expected,"a","succeeded",{"label":"order"}))
    print(missing(db,"batch-1",expected))
