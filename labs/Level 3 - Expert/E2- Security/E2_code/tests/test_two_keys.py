"""The challenge: change RESOLVEDESK_KEY without a failed request."""
import logging

import pytest
from fastapi.testclient import TestClient

import app

if not hasattr(app, "keys_in"):
    pytest.skip("app.keys_in is the challenge", allow_module_level=True)


@pytest.fixture
def call(jobs_db):
    def run(setting, header):
        app.app.state.key = setting.encode()
        client = TestClient(app.app, raise_server_exceptions=False)
        return client.get("/v1/jobs/evt_none", headers={"Authorization": header} if header else {}).status_code
    return run


@pytest.mark.parametrize("key, status", [("new", 404), ("old", 404), ("new,old", 401), ("ne", 401), ("", 401)])
def test_challenge_both_keys_work_during_the_change(call, key, status):
    assert call("new,old", f"Bearer {key}") == status


def test_challenge_the_old_key_is_dead_afterwards(call):
    assert (call("new", "Bearer new"), call("new", "Bearer old"), call("new", None)) == (404, 401, 401)


def test_challenge_parts():
    assert (app.keys_in(b"new"), app.keys_in(b"new,old"), app.keys_in(b"new,"), app.keys_in(b"")) == \
        ([b"new"], [b"new", b"old"], [b"new"], [])


@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer ", "Bearer  "])
def test_challenge_a_comma_too_many_opens_no_door(call, header):
    assert call("new,", header) == call(",new", header) == 401


def test_challenge_the_log_says_that_the_old_key_is_in_use(call, caplog):
    with caplog.at_level(logging.INFO):
        call("new,old", "Bearer new")
        assert "old key" not in caplog.text
        call("new,old", "Bearer old")
    assert "old key" in caplog.text and "Bearer" not in caplog.text
