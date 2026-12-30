"""pytest tests                     checks your code in starter/
pytest tests --target solution    checks the supplied solution

The tests start the mock on a free port. The real SDK talks to it over HTTP."""
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn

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
