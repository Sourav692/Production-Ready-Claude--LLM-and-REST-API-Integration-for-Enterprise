"""python -m pytest -q tests                      your code in starter/
python -m pytest -q tests --target solution    the solution

Do not copy this file into the project. The one that is there already knows more."""
import sys
from pathlib import Path


def pytest_addoption(parser):
    parser.addoption("--target", default="starter", choices=["starter", "solution"])


def pytest_configure(config):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / config.getoption("--target")))
