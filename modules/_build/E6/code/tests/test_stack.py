"""One command for all programs, and no way to a real service, unless you ask for the real Claude."""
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


def test_real_opens_the_way_to_claude_and_to_nothing_else(made, tmp_path, monkeypatch):
    real = stack.Stack(tmp_path, claude="real")
    assert real.env["ANTHROPIC_API_KEY"] == "a-key-from-outside" and "ANTHROPIC_BASE_URL" not in real.env
    assert "mock_claude" not in real.ports and "mock_claude" in made.ports
    assert "LEASE_SECONDS" not in real.env and real.env["RETRY_SECONDS"] == "7"  # the usual times, or yours
    assert all(real.env[name] == value for name, value in stack.FIXED.items() if not name.startswith("ANTHROPIC_"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", stack.FAKE_KEY)
    assert "ANTHROPIC_API_KEY" not in stack.Stack(tmp_path, claude="real").env  # or it would hide your ant login


def test_openrouter_gets_no_key_from_these_programs(made, tmp_path):
    env = (through := stack.Stack(tmp_path, claude="openrouter")).env
    assert env["ANTHROPIC_BASE_URL"] == stack.BRIDGE and env["ANTHROPIC_API_KEY"] == stack.FAKE_KEY
    assert "mock_claude" not in through.ports and "LEASE_SECONDS" not in env
    assert all(env[name] == value for name, value in stack.FIXED.items() if name != "ANTHROPIC_BASE_URL")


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
