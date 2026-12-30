import logging
import time

import pytest
from conftest import KEY, bearer, sign

ORDER = "/v1/orders/ord_0001"  # belongs to cust_001
FORM = {"grant_type": "client_credentials"}


@pytest.fixture
def secret(app):
    from orders_auth import add_client
    return add_client(app.state.db_path, "resolvedesk", ["orders:read", "refunds:write"])


# --- getting a token
def test_token_endpoint_gives_a_working_token(anyone, secret):
    r = anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", secret))
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    assert r.json()["token_type"] == "Bearer" and r.json()["expires_in"] == 60
    head = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert anyone.get(ORDER, headers=head).status_code == 200


def test_token_endpoint_refuses(anyone, secret):
    def ask(auth=("resolvedesk", secret), **form):
        r = anyone.post("/oauth/token", data={**FORM, **form}, auth=auth)
        return r.status_code, r.json()["error"]
    assert ask(auth=("resolvedesk", "wrong")) == (401, "invalid_client")
    assert ask(auth=("nobody", secret)) == (401, "invalid_client")
    assert ask(auth=None) == (401, "invalid_client")
    assert ask(scope="orders:read admin") == (400, "invalid_scope")
    assert ask(grant_type="password") == (400, "unsupported_grant_type")
    twice = anyone.post("/oauth/token", content="grant_type=client_credentials&scope=a&scope=b",
                        auth=("resolvedesk", secret))
    assert (twice.status_code, twice.json()["error"]) == (400, "invalid_request")


def test_token_can_ask_for_less(anyone, secret):
    r = anyone.post("/oauth/token", data={**FORM, "scope": "orders:read"},
                    auth=("resolvedesk", secret))
    assert r.status_code == 200 and r.json()["scope"] == "orders:read"
    head = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert anyone.post(f"{ORDER}/refunds", json={"amount": 5}, headers=head).status_code == 403


def test_token_endpoint_limits_each_client(anyone, secret):
    ask = lambda: anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", secret))
    codes = [ask().status_code for _ in range(10)]
    assert codes == [200] * 10
    r = ask()
    assert r.status_code == 429 and 1 <= int(r.headers["retry-after"]) <= 10


def test_two_secrets_work_during_rotation(app, anyone, secret):
    from orders_auth import add_client, find_secrets, revoke_old
    new = add_client(app.state.db_path, "resolvedesk", ["orders:read"])
    ask = lambda s: anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", s)).status_code
    assert (ask(secret), ask(new)) == (200, 200)
    assert revoke_old(app.state.db_path, "resolvedesk") == 1
    assert (ask(secret), ask(new)) == (401, 200)
    assert new not in str(find_secrets(app.state.db_path, "resolvedesk"))  # only a hash


# --- checking a token
def test_good_token_passes_the_door(anyone):
    r = anyone.get(ORDER)
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert anyone.get(ORDER, headers=bearer()).status_code == 200


def test_every_route_needs_a_token(app, anyone):
    from orders_auth import PUBLIC_PATHS
    checked = 0
    for route in app.routes:
        if getattr(route, "dependant", None) is None or route.path in PUBLIC_PATHS:
            continue  # /docs and /openapi.json hold no customer data
        path = route.path.replace("{order_id}", "ord_0001")
        for method in route.methods:
            assert anyone.request(method, path).status_code == 401, f"{method} {path}"
            checked += 1
    assert checked >= 5


def test_every_route_needs_a_token_even_a_forgotten_one(app, anyone):
    """Someone adds a route next month and does not think about login."""
    before = list(app.router.routes)
    app.add_api_route("/v1/forgotten", lambda: {"data": "private"})
    try:
        assert anyone.get("/v1/forgotten").status_code == 401
        assert anyone.get("/v1/forgotten", headers=bearer()).status_code == 200
    finally:
        app.router.routes[:] = before


BAD_TOKENS = {
    "wrong_signature": {"key": b"another-key-another-key-another-key!"},
    "expired": {"exp": int(time.time()) - 1},
    "wrong_issuer": {"iss": "https://login.example.com"},
    "wrong_audience": {"aud": "billing-api"},
    "no_expiry": {"drop": ["exp"]},
    "no_issuer": {"drop": ["iss"]},
    "no_audience": {"drop": ["aud"]},
    "alg_none": {"key": None, "alg": "none"},
    "other_algorithm": {"alg": "HS512"},
    "not_an_access_token": {"typ": "JWT"},
}


@pytest.mark.parametrize("name", BAD_TOKENS)
def test_bad_token_is_401(anyone, name):
    assert anyone.get(ORDER, headers=bearer()).status_code == 200  # a good one works
    r = anyone.get(ORDER, headers=bearer(**BAD_TOKENS[name]))
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == 'Bearer error="invalid_token"'


def test_bad_token_edited_payload(anyone):
    """Give yourself a new scope and keep the old signature."""
    weak, strong = sign(scope="orders:read"), sign()
    head, _, signature = weak.split(".")
    forged = ".".join([head, strong.split(".")[1], signature])
    assert anyone.get(ORDER, headers=bearer()).status_code == 200
    assert anyone.get(ORDER, headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    assert anyone.get(ORDER, headers={"Authorization": "Bearer junk"}).status_code == 401


def test_bad_token_host_header_cannot_open_the_door(anyone):
    r = anyone.get(ORDER, headers={"Host": "127.0.0.1/oauth/token?"})
    assert r.status_code == 401


# --- what a caller may do
def test_scope_limits_a_program(anyone):
    head = bearer(sub="reporting", client_id="reporting", scope="orders:read")
    assert anyone.get(ORDER, headers=head).status_code == 200
    r = anyone.post(f"{ORDER}/refunds", json={"amount": 5}, headers=head)
    assert r.status_code == 403 and 'scope="refunds:write"' in r.headers["www-authenticate"]
    assert anyone.get(ORDER, headers=bearer(scope="refunds:write")).status_code == 403


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_scope_person_sees_only_their_own_orders(anyone, version):
    head = bearer(sub="cust_001", client_id="resolvedesk-web", scope="orders:read")
    get = lambda path, **params: anyone.get(f"/{version}/orders{path}", headers=head, params=params)
    mine = get("", limit=100).json()["data"]
    assert len(mine) == 13 and {o["customer_id"] for o in mine} == {"cust_001"}
    assert get("", customer_id="cust_002").status_code == 403
    assert get("/ord_0001").status_code == 200
    assert get("/ord_0002").status_code == 404
    assert get("/ord_0002").json() == get("/nope").json()  # the same answer for both


def test_scope_person_cannot_refund_another_order(anyone):
    head = bearer(sub="cust_001", client_id="resolvedesk-web", scope="refunds:write")
    r = anyone.post("/v1/orders/ord_0002/refunds", json={"amount": 5}, headers=head)
    assert r.status_code == 404


# --- logs
def test_logs_hold_no_secret_and_no_token(app, anyone, secret, caplog):
    caplog.set_level(logging.DEBUG)
    good = anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", secret)).json()
    anyone.post("/oauth/token", data=FORM, auth=("resolvedesk", "wrong-secret"))
    old = sign(exp=int(time.time()) - 1)
    for text in (good["access_token"], old):
        anyone.get(ORDER, headers={"Authorization": f"Bearer {text}"})
    logged = caplog.text + repr(app.state.auth)
    assert "ExpiredSignatureError" in logged  # the reason is there
    for hidden in (secret, "wrong-secret", good["access_token"], old, KEY.decode()):
        assert hidden not in logged
