"""Two SQLite stores simulate an outbox and a duplicate-safe consumer."""
import sqlite3

def init(source,sink):
    source.executescript("CREATE TABLE action(id TEXT PRIMARY KEY, payload TEXT);"
      "CREATE TABLE outbox(id TEXT PRIMARY KEY, payload TEXT, sent INTEGER DEFAULT 0);")
    sink.executescript("CREATE TABLE notification(id TEXT PRIMARY KEY, payload TEXT);")

def create(source,key,payload,crash=False):
    # TODO: Create the business row and outbox event in the same transaction; compare payload on duplicate ID; inject a failure before event insertion.
    raise NotImplementedError("Complete the production lab exercise")

def deliver(source,sink,key,drop_ack=False):
    # TODO: Read pending event, commit idempotent consumer effect, simulate lost ack, mark sent only after acknowledgement.
    raise NotImplementedError("Complete the production lab exercise")

if __name__=="__main__":
    a,b=sqlite3.connect(":memory:"),sqlite3.connect(":memory:")
    init(a,b);create(a,"evt1","review requested")
    try:deliver(a,b,"evt1",True)
    except RuntimeError:pass
    deliver(a,b,"evt1")
    assert b.execute("SELECT COUNT(*) FROM notification").fetchone()==(1,)
    print("Outbox passed: lost acknowledgement replayed without duplicate effect")
