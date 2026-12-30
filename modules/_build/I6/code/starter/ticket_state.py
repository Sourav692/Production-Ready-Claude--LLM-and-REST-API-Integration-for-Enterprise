"""Is a ticket closed? The events that tell us may arrive twice and in the wrong order."""
import sqlite3


# TODO challenge: remember the state of each ticket in a table of its own.
def record(db: sqlite3.Connection, ticket_id: str, version: int, closed: bool) -> None:
    """version counts the changes of a ticket at the sender. The highest one tells the truth."""


def is_closed(db: sqlite3.Connection, ticket_id: str) -> bool:
    return False
