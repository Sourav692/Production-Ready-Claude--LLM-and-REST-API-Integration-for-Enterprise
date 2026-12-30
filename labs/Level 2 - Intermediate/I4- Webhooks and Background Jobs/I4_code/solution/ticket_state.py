"""Is a ticket closed? The events that tell us may arrive twice and in the wrong order."""
import sqlite3

TABLE = "CREATE TABLE IF NOT EXISTS ticket_state (ticket_id TEXT PRIMARY KEY, version INTEGER NOT NULL, closed INTEGER NOT NULL)"


def record(db: sqlite3.Connection, ticket_id: str, version: int, closed: bool) -> None:
    """version counts the changes of a ticket at the sender. The highest one tells the truth."""
    with db:
        db.execute(TABLE)
        db.execute("""INSERT INTO ticket_state VALUES (?, ?, ?) ON CONFLICT (ticket_id) DO UPDATE
                      SET version = excluded.version, closed = excluded.closed
                      WHERE excluded.version > ticket_state.version""", (ticket_id, version, closed))


def is_closed(db: sqlite3.Connection, ticket_id: str) -> bool:
    db.execute(TABLE)
    row = db.execute("SELECT closed FROM ticket_state WHERE ticket_id = ?", (ticket_id,)).fetchone()
    return bool(row and row["closed"])
