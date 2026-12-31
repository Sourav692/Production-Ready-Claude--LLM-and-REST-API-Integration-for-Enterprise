import json
import sqlite3

def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS inbox (batch TEXT, item TEXT, payload TEXT, PRIMARY KEY(batch,item))")

def ingest(db, batch, expected, item, status, result):
    # TODO: Validate manifest and terminal status, insert atomically, compare duplicate payloads.
    raise NotImplementedError("Complete the production lab exercise")

def missing(db,batch,expected):
    # TODO: Compute manifest IDs absent from durable inbox.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    db = sqlite3.connect(":memory:")
    init(db)
    expected = {"a","b"}
    print(ingest(db,"batch-1",expected,"a","succeeded",{"label":"order"}))
    print(ingest(db,"batch-1",expected,"a","succeeded",{"label":"order"}))
    print(missing(db,"batch-1",expected))
