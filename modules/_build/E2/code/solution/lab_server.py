"""The mock Orders API inside another program, with an empty database. For attack.py and rotate.py."""
import os
import socket
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import uvicorn

import orders_api
import orders_auth


@contextmanager
def orders_server(token_seconds: int = 60) -> Iterator[tuple[str, str]]:
    """Gives the address and the path of the database. The login of the worker is in the environment."""
    state = orders_api.app.state
    state.db_path = str(Path(tempfile.mkdtemp()) / "orders.db")
    state.chaos.fail_rate = state.chaos.slow_rate = 0
    state.auth.token_seconds, state.auth.token_limit = token_seconds, 1000
    log_in(state.db_path)
    listener = socket.create_server(("127.0.0.1", 0))
    web = uvicorn.Server(uvicorn.Config(orders_api.app, log_level="error"))
    thread = threading.Thread(target=web.run, args=([listener],), daemon=True)
    thread.start()
    while not web.started:
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}", state.db_path
    finally:
        web.should_exit = True
        thread.join()


def log_in(path: str) -> None:
    """Make a new secret for the worker, and use it from now on. Older secrets keep working."""
    os.environ["ORDERS_CLIENT_ID"] = "resolvedesk-refunds"
    os.environ["ORDERS_CLIENT_SECRET"] = orders_auth.add_client(path, "resolvedesk-refunds", ["orders:read", "refunds:write"])
