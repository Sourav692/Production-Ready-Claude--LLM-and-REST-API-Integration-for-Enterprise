"""pytest tests                     checks your code in starter/
pytest tests --target solution    checks the supplied solution"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def pytest_addoption(parser):
    parser.addoption("--target", default="starter", choices=["starter", "solution"])


def pytest_configure(config):
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / config.getoption("--target")))


@pytest.fixture
def app(tmp_path):
    """The API with a fresh database and all chaos off."""
    from orders_api import Chaos, app
    app.state.db_path = str(tmp_path / "orders.db")
    app.state.chaos = Chaos(fail_rate=0, slow_rate=0, slow_seconds=0)
    return app


@pytest.fixture
def api(app):
    return TestClient(app)
