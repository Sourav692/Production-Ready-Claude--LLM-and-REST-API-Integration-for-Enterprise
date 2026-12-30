"""pytest tests                     checks your code in starter/
pytest tests --target solution    checks the supplied solution"""
import sys
import time
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

KEY = b"test-only-signing-key-" * 4


def pytest_addoption(parser):
    parser.addoption("--target", default="starter", choices=["starter", "solution"])


def pytest_configure(config):
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / config.getoption("--target")))


def sign(key=KEY, alg="HS256", typ="at+jwt", drop=(), **changes):
    """Make a token without using the code under test."""
    claims = {"iss": "http://127.0.0.1:9001", "aud": "orders-api", "sub": "resolvedesk",
              "client_id": "resolvedesk", "scope": "orders:read refunds:write",
              "exp": int(time.time()) + 60, **changes}
    for name in drop:
        del claims[name]
    return jwt.encode(claims, key, algorithm=alg, headers={"typ": typ})


def bearer(**changes):
    return {"Authorization": f"Bearer {sign(**changes)}"}


@pytest.fixture
def app(tmp_path):
    """The API with a fresh database, a known signing key and all chaos off."""
    from orders_api import Chaos, app
    from orders_auth import AuthState
    app.state.db_path = str(tmp_path / "orders.db")
    app.state.chaos = Chaos(fail_rate=0, slow_rate=0, slow_seconds=0)
    app.state.auth = AuthState(signing_key=KEY, token_seconds=60, token_limit=10)
    return app


@pytest.fixture
def anyone(app):
    """A client without a token."""
    return TestClient(app)


@pytest.fixture
def api(app):
    """A client logged in as the ResolveDesk service."""
    return TestClient(app, headers=bearer())
