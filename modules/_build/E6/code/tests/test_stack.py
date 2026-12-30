"""One command for all programs, and no way to a real service."""
import sqlite3

import pytest

import stack


@pytest.fixture
def made(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key-from-outside")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    monkeypatch.setenv("TENANT", "second_shop")
    monkeypatch.setenv("RETRY_SECONDS", "7")
    return stack.Stack(tmp_path)


def test_a_key_from_outside_never_gets_in(made):
    assert made.env["ANTHROPIC_API_KEY"] == "not-a-real-key" and made.env["ANTHROPIC_BASE_URL"].startswith("http://127.0.0.1:")


def test_every_address_is_this_computer(made):
    assert all(made.env[name].startswith("http://127.0.0.1:") for name in made.env if name in stack.FIXED and name.endswith("_URL"))


def test_data_stays_in_the_folder(made, tmp_path):
    assert all(made.env[name].startswith(str(tmp_path.resolve())) for name in stack.FILES)


def test_you_can_change_the_usual_settings(made, tmp_path):
    assert made.env["RETRY_SECONDS"] == "7" and "TENANT" not in made.env
    assert stack.Stack(tmp_path, RETRY_SECONDS="2").env["RETRY_SECONDS"] == "2"


def test_app_and_worker_have_different_logins_for_both_shops(made):
    ids = [value for login in made.logins.values() for name, value in login.items() if name.endswith("_ID")]
    with sqlite3.connect(made.env["ORDERS_DB"]) as db:
        known = {row[0]: row[1] for row in db.execute("SELECT client_id, scopes FROM clients")}
    assert "refunds" not in known["resolvedesk"] + known["resolvedesk@second_shop"]
    assert "refunds:write" in known["resolvedesk-refunds"] and "refunds:write" in known["resolvedesk-refunds@second_shop"]
    assert sorted(ids) == ["resolvedesk", "resolvedesk-refunds", "resolvedesk-refunds@second_shop", "resolvedesk@second_shop"]
