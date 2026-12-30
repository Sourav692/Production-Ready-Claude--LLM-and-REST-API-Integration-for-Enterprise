"""The mocks inside another program, with an empty database. For attack.py, rotate.py, leaks.py, and since E5 for
compare.py and snoop.py, which also need the MCP server."""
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
    with running(orders_api.app) as url:
        yield url, state.db_path


@contextmanager
def running(app, listener: socket.socket | None = None) -> Iterator[str]:
    """Gives the address of the app, on a free port."""
    listener = listener or socket.create_server(("127.0.0.1", 0))
    web = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    thread = threading.Thread(target=web.run, args=([listener],), daemon=True)
    thread.start()
    while not web.started:
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}"
    finally:
        web.should_exit = True
        thread.join()


@contextmanager
def orders_tools(orders: str, key: str) -> Iterator[str]:
    """orders_mcp.py in front of this Orders API. Gives its address, which is also in every token."""
    import orders_mcp
    from token_client import orders_http
    listener = socket.create_server(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{listener.getsockname()[1]}/mcp"
    with running(orders_mcp.build(key, url, lambda: orders_http(orders)).streamable_http_app(), listener):
        yield url


def log_in(path: str) -> None:
    """Make a new secret for the worker, and use it from now on. Older secrets keep working."""
    os.environ["ORDERS_CLIENT_ID"] = "resolvedesk-refunds"
    os.environ["ORDERS_CLIENT_SECRET"] = orders_auth.add_client(path, "resolvedesk-refunds", ["orders:read", "refunds:write"])
