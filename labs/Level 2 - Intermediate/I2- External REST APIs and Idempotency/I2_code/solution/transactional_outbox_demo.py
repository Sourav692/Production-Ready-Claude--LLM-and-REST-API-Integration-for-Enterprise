"""Two SQLite stores simulate an outbox and a duplicate-safe consumer."""
import sqlite3

def init(source,sink):
    source.executescript("CREATE TABLE action(id TEXT PRIMARY KEY, payload TEXT);"
      "CREATE TABLE outbox(id TEXT PRIMARY KEY, payload TEXT, sent INTEGER DEFAULT 0);")
    sink.executescript("CREATE TABLE notification(id TEXT PRIMARY KEY, payload TEXT);")

def create(source,key,payload,crash=False):
    with source:
        old=source.execute("SELECT payload FROM action WHERE id=?",(key,)).fetchone()
        if old:
            if old[0]!=payload:raise ValueError("intent conflict")
            return
        source.execute("INSERT INTO action VALUES(?,?)",(key,payload))
        if crash:raise RuntimeError("before outbox insert")
        source.execute("INSERT INTO outbox(id,payload) VALUES(?,?)",(key,payload))

def deliver(source,sink,key,drop_ack=False):
    row=source.execute("SELECT payload,sent FROM outbox WHERE id=?",(key,)).fetchone()
    if row is None:raise LookupError("event missing")
    payload,sent=row
    if sent:return
    with sink:
        old=sink.execute("SELECT payload FROM notification WHERE id=?",(key,)).fetchone()
        if old and old[0]!=payload:raise ValueError("event conflict")
        if not old:sink.execute("INSERT INTO notification VALUES(?,?)",(key,payload))
    if drop_ack:raise RuntimeError("ack lost")
    with source:
        source.execute("UPDATE outbox SET sent=1 WHERE id=?",(key,))

if __name__=="__main__":
    a,b=sqlite3.connect(":memory:"),sqlite3.connect(":memory:")
    init(a,b);create(a,"evt1","review requested")
    try:deliver(a,b,"evt1",True)
    except RuntimeError:pass
    deliver(a,b,"evt1")
    assert b.execute("SELECT COUNT(*) FROM notification").fetchone()==(1,)
    print("Outbox passed: lost acknowledgement replayed without duplicate effect")
