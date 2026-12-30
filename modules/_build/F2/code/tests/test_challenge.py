import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest

BACK = "http://127.0.0.1:8000/callback"
VERIFIER = "a-long-random-text-that-only-the-app-knows-12345"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


@pytest.fixture
def web(app):
    pytest.importorskip("user_login", reason="challenge not started")
    from fastapi.testclient import TestClient
    return TestClient(app, follow_redirects=False)


def authorize(web, **changes):
    return web.get("/oauth/authorize", params={
        "response_type": "code", "client_id": "resolvedesk-web", "redirect_uri": BACK,
        "state": "xyz", "code_challenge": CHALLENGE, "code_challenge_method": "S256",
        "login": "cust_001", **changes})


def answer(r):
    assert r.status_code == 302 and r.headers["location"].startswith(BACK + "?")
    return {k: v[0] for k, v in parse_qs(urlsplit(r.headers["location"]).query).items()}


def redeem(web, code, **changes):
    return web.post("/oauth/token", data={
        "grant_type": "authorization_code", "code": code, "client_id": "resolvedesk-web",
        "redirect_uri": BACK, "code_verifier": VERIFIER, **changes})


def test_customer_logs_in_and_sees_only_their_orders(web):
    back = answer(authorize(web))
    assert back["state"] == "xyz"
    r = redeem(web, back["code"])
    assert r.status_code == 200 and r.json()["scope"] == "orders:read"
    head = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert web.get("/v1/orders/ord_0001", headers=head).status_code == 200
    assert web.get("/v1/orders/ord_0002", headers=head).status_code == 404
    refund = web.post("/v1/orders/ord_0001/refunds", json={"amount": 5}, headers=head)
    assert refund.status_code == 403


def test_code_works_once(web):
    code = answer(authorize(web))["code"]
    assert redeem(web, code).status_code == 200
    r = redeem(web, code)
    assert (r.status_code, r.json()["error"]) == (400, "invalid_grant")


@pytest.mark.parametrize("change", [
    {"code_verifier": "a-stolen-code-without-the-right-verifier-1234"}, {"code_verifier": ""},
    {"client_id": "other-app"}, {"redirect_uri": "http://127.0.0.1:8000/other"}])
def test_stolen_code_is_useless(web, change):
    code = answer(authorize(web))["code"]
    assert redeem(web, code, **change).json()["error"] == "invalid_grant"
    assert redeem(web, code).status_code == 400  # the failed try used it up


def test_unknown_address_gets_no_redirect(web):
    for change in ({"redirect_uri": "http://evil.example/callback"}, {"client_id": "nobody"},
                   {"redirect_uri": BACK + ".evil.example"}):
        assert authorize(web, **change).status_code == 400


def test_plain_pkce_is_refused(web):
    assert answer(authorize(web, code_challenge_method="plain"))["error"] == "invalid_request"
