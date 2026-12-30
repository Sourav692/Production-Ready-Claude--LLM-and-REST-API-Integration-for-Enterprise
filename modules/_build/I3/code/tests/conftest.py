"""pytest tests                     checks your code in starter/
pytest tests --target solution    checks the supplied solution

The tests start the mock on a free port. The real SDK talks to it over HTTP."""
import os
import socket
import sys
import threading
import time
from pathlib import Path

import jwt
import pytest
import uvicorn
from fastapi.testclient import TestClient

listener = socket.create_server(("127.0.0.1", 0))


def pytest_addoption(parser):
    parser.addoption("--target", default="starter", choices=["starter", "solution"])


def pytest_configure(config):
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / config.getoption("--target")))
    # Set before first_call is imported, so that no test can reach the real API.
    os.environ["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{listener.getsockname()[1]}"
    os.environ["ANTHROPIC_API_KEY"] = "not-a-real-key"
    os.environ.pop("CLAUDE_MODEL", None)


@pytest.fixture(scope="session")
def server():
    from mock_claude import app
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, args=([listener],), daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield app.state
    server.should_exit = True
    thread.join()


@pytest.fixture
def mock(server):
    """mock.next plans events. mock.seen holds the requests that arrived."""
    server.next, server.seen, server.slow_seconds = [], [], 1
    return server


def serve(app) -> tuple[uvicorn.Server, threading.Thread, str]:
    listener = socket.create_server(("127.0.0.1", 0))
    web = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=web.run, args=([listener],), daemon=True)
    thread.start()
    while not web.started:
        assert thread.is_alive(), "the server did not start"
        time.sleep(0.01)
    return web, thread, f"http://127.0.0.1:{listener.getsockname()[1]}"


@pytest.fixture(scope="session")
def serving():
    return serve


@pytest.fixture(scope="module")
def orders(tmp_path_factory):
    """The mock Orders API from F1 and F2, without its planned bad days. Gives its state and its address."""
    import orders_api
    import orders_auth
    path = str(tmp_path_factory.mktemp("db") / "orders.db")
    state = orders_api.app.state
    before = state.db_path, state.chaos.fail_rate, state.chaos.slow_rate
    state.db_path, state.chaos.fail_rate, state.chaos.slow_rate = path, 0, 0
    state.auth.token_limit, limit = 10_000, state.auth.token_limit  # many tests log in, one after another
    os.environ["ORDERS_CLIENT_ID"] = "resolvedesk"
    os.environ["ORDERS_CLIENT_SECRET"] = orders_auth.add_client(path, "resolvedesk", ["orders:read"])
    web, thread, url = serve(orders_api.app)
    yield state, url
    web.should_exit = True
    thread.join()
    state.db_path, state.chaos.fail_rate, state.chaos.slow_rate = before
    state.auth.token_limit = limit


# --- the Orders API without a server, as in F2
SIGNING_KEY = b"test-only-signing-key-" * 4


def bearer(**changes):
    claims = {"iss": "http://127.0.0.1:9001", "aud": "orders-api", "sub": "resolvedesk", "client_id": "resolvedesk",
              "scope": "orders:read refunds:write", "exp": int(time.time()) + 60, **changes}
    return {"Authorization": "Bearer " + jwt.encode(claims, SIGNING_KEY, algorithm="HS256", headers={"typ": "at+jwt"})}


@pytest.fixture
def app(tmp_path):
    from orders_api import Chaos, app
    from orders_auth import AuthState
    app.state.db_path = str(tmp_path / "orders.db")
    app.state.chaos = Chaos(fail_rate=0, slow_rate=0, slow_seconds=0)
    app.state.auth = AuthState(signing_key=SIGNING_KEY, token_seconds=60, token_limit=10)
    return app


@pytest.fixture
def api(app):
    return TestClient(app, headers=bearer())
