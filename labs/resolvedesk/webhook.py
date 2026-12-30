import hashlib
import hmac
import sqlite3
import time


def verify(secret: bytes, body: bytes, timestamp: str, signature: str,
           now: float | None = None, tolerance: int = 300) -> bool:
    """HMAC over the raw body. Verify before parsing the JSON."""
    if not timestamp.isdigit():
        return False
    if abs((now or time.time()) - int(timestamp)) > tolerance:
        return False  # blocks replays of old requests
    expected = hmac.new(secret, timestamp.encode() + b"." + body, hashlib.sha256)
    return hmac.compare_digest(expected.hexdigest().encode(), signature.encode())


def accept_once(db: sqlite3.Connection, event_id: str, payload: str) -> bool:
    """True for a new event. One insert both dedups and queues it."""
    with db:
        cur = db.execute(
            "INSERT OR IGNORE INTO jobs(event_id, payload, status) "
            "VALUES (?, ?, 'queued')", (event_id, payload))
    return cur.rowcount == 1
