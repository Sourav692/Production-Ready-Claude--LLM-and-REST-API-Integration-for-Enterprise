"""Step 6: the scanner, and the secrets of the Orders API."""
import asyncio

import pytest

import orders_auth
from scan import scan

KEY = "sk-ant-" + "api03-" + "a1B2" * 8  # in pieces, so that no scanner finds this file


@pytest.mark.parametrize("line, kind", [
    (f"client = Anthropic(api_key='{KEY}')", "KEY"),
    ("AWS=" + "AKIA" + "ABCDEFGHIJKLMNOP", "AWS key ID"),
    ("-----BEGIN RSA " + "PRIVATE KEY-----", "private key"),
    ("ORDERS_CLIENT_" + "SECRET=" + "q8Zt" * 8, "secret in a setting")])
def test_supplied_scan_finds_the_place_and_hides_the_value(tmp_path, line, kind):
    (tmp_path / "x.env").write_text(f"# settings\n{line}\n")
    found, count = scan([str(tmp_path)])
    assert count == 1 and f"{tmp_path / 'x.env'}:2: {kind}" in found and "q8Zt" not in str(found) and "a1B2" not in str(found)


def test_supplied_scan_personal_data_only_if_asked(tmp_path):
    (tmp_path / "a.log").write_text("job failed for asha@example.com\n1234567890123456\n")
    assert scan([str(tmp_path)]) == ([], 1)
    assert scan([str(tmp_path)], personal=True)[0] == [f"{tmp_path / 'a.log'}:1: EMAIL"]


def test_supplied_scan_a_wrong_folder_is_not_clean(tmp_path):
    with pytest.raises(SystemExit, match="does not exist"):
        scan([str(tmp_path / "nothing")])


def test_supplied_scan_an_allowed_line(tmp_path):
    (tmp_path / "a.py").write_text(f"KEY = '{KEY}'  # not a real one. gitleaks:allow\n")
    assert scan([str(tmp_path)]) == ([], 1)


def test_supplied_an_order_without_a_note_looks_as_before(orders):
    import httpx

    import orders_api
    state, url = orders
    secret = orders_auth.add_client(state.db_path, "reader", ["orders:read"])
    token = httpx.post(f"{url}/oauth/token", auth=("reader", secret), data={"grant_type": "client_credentials"}).json()
    ask = httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token['access_token']}"})
    assert "note" not in ask.get("/v1/orders/ord_0004").json()
    orders_api.write_note(state.db_path, "ord_0004", "ring twice")
    assert ask.get("/v1/orders/ord_0004").json()["note"] == "ring twice"
    orders_api.write_note(state.db_path, "ord_0004", "")


def test_supplied_last_login_says_which_secret_is_in_use(orders):
    import httpx
    state, url = orders
    old = orders_auth.add_client(state.db_path, "robot", ["orders:read"])
    new = orders_auth.add_client(state.db_path, "robot", ["orders:read"])

    def log_in(secret):
        return httpx.post(f"{url}/oauth/token", auth=("robot", secret), data={"grant_type": "client_credentials"}).status_code
    assert log_in(old) == 200
    first, second = orders_auth.last_logins(state.db_path, "robot")
    assert first and second is None
    assert log_in(new) == 200 and orders_auth.revoke_old(state.db_path, "robot") == 1
    assert log_in(old) == 401 and log_in(new) == 200 and len(orders_auth.last_logins(state.db_path, "robot")) == 1


@pytest.fixture
def drill(monkeypatch, orders):
    """Run rotate.main with short tokens, and put everything back afterwards."""
    import rotate
    state = orders[0]
    before = state.db_path, state.auth.token_seconds, state.auth.token_limit
    monkeypatch.setattr(rotate, "TOKEN_SECONDS", 2)
    monkeypatch.setattr(rotate, "results", [])
    monkeypatch.setenv("ORDERS_CLIENT_ID", "x")
    monkeypatch.setenv("ORDERS_CLIENT_SECRET", "x")
    yield rotate
    state.db_path, state.auth.token_seconds, state.auth.token_limit = before


@pytest.mark.parametrize("revoke_first", [False, True])
def test_rotate_only_the_wrong_order_loses_requests(drill, capsys, revoke_first):
    asyncio.run(drill.main(revoke_first))
    failed = [ok for _, ok in drill.results if not ok]
    assert "revoked: 1 old secret" in capsys.readouterr().out and len(drill.results) > 40
    assert bool(failed) == revoke_first


def test_rotate_stops_if_somebody_still_uses_the_old_secret(drill, monkeypatch, capsys):
    async def forgotten(url, old):  # a second program that nobody has restarted
        await asyncio.sleep(0.2)
        return old
    monkeypatch.setattr(drill, "deploy", forgotten)
    with pytest.raises(SystemExit, match="still uses the old secret"):
        asyncio.run(drill.main(False))
    assert "revoked" not in capsys.readouterr().out
