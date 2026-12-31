"""Local SQLite demo. No network and no payment side effects."""
import sqlite3
import tempfile
from pathlib import Path

def init(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, amount INTEGER);
        CREATE TABLE IF NOT EXISTS checkpoint(id INTEGER PRIMARY KEY, cursor INTEGER);
        INSERT OR IGNORE INTO checkpoint VALUES(1, 0);
    """)

def sync_page(db, snapshot, *, crash=False):
    # TODO (Step 10): Read the checkpoint, pick the next page, upsert the rows and advance the cursor in one transaction. Inject the crash before commit.
    raise NotImplementedError("Complete the production lab TODO")

if __name__ == "__main__":
    snapshot = [(i, i * 100) for i in range(1, 7)]
    with tempfile.TemporaryDirectory() as path:
        location = Path(path) / "sync.sqlite"
        db = sqlite3.connect(location)
        init(db)
        assert sync_page(db, snapshot)
        try:
            sync_page(db, snapshot, crash=True)
        except RuntimeError:
            pass
        assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 2
        assert db.execute("SELECT cursor FROM checkpoint").fetchone()[0] == 2
        db.close()
        db = sqlite3.connect(location)
        while sync_page(db, snapshot):
            pass
        assert db.execute("SELECT id,amount FROM orders ORDER BY id").fetchall() == snapshot
        assert db.execute("SELECT cursor FROM checkpoint").fetchone()[0] == 6
        db.close()
        print("Crash recovery passed: 6 orders, 6 unique, no missing rows")
