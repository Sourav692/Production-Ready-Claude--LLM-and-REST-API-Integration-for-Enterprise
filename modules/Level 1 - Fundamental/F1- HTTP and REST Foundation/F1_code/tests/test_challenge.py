import pytest

URL = "/v2/orders/ord_0004"


@pytest.fixture
def api2(app):
    pytest.importorskip("orders_api_challenge", reason="challenge not started")
    from fastapi.testclient import TestClient
    return TestClient(app)


def test_two_agents_cannot_overwrite_each_other(api2):
    tag = api2.get(URL).headers["etag"]  # both agents read the same version
    first = api2.patch(URL, json={"status": "shipped"}, headers={"If-Match": tag})
    second = api2.patch(URL, json={"status": "cancelled"}, headers={"If-Match": tag})
    assert first.status_code == 200 and first.headers["etag"] != tag
    assert second.status_code == 412
    assert api2.get(URL).json()["status"] == "shipped"
    again = api2.patch(URL, json={"status": "delivered"},
                       headers={"If-Match": first.headers["etag"]})
    assert again.status_code == 200


def test_if_match_is_required(api2):
    assert api2.patch(URL, json={"status": "shipped"}).status_code == 428


def test_bad_status_and_missing_order(api2):
    head = {"If-Match": '"x"'}
    assert api2.patch(URL, json={"status": "lost"}, headers=head).status_code == 422
    assert api2.patch("/v2/orders/nope", json={"status": "open"}, headers=head).status_code == 404
