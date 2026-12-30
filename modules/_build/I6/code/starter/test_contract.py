"""Do the systems that we call still look as we expect? With every commit, this asks our mocks.
Every night, test_live.py asks the real sandboxes, with the same contracts and the same functions."""
import asyncio

import httpx
import pytest

from contracts import ORDER, ORDERS_PAGE, SALESFORCE_PAGE, problems


# [ask]
async def ask_orders(http: httpx.AsyncClient) -> list[str]:
    """http is logged in, and its address ends with /v1."""
    page = (await http.get("/orders", params={"limit": 2})).raise_for_status().json()
    if found := problems(ORDERS_PAGE, page):
        return found
    one = (await http.get(f"/orders/{page['data'][0]['id']}")).raise_for_status().json()
    return problems(ORDER, one)


async def ask_salesforce(http: httpx.AsyncClient) -> list[str]:
    """http is logged in."""
    r = await http.get("/services/data/v67.0/query", params={"q": "SELECT Id, Subject, Status FROM Case LIMIT 5"})
    return problems(SALESFORCE_PAGE, r.raise_for_status().json())
# [/ask]


def inside(app, path: str = "", **options) -> httpx.AsyncClient:
    """Talks to an app in this process. No port and no network."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url=f"http://mock{path}", **options)


@pytest.fixture
def orders_api(tmp_path):
    """The mock Orders API with an empty database and without its bad days."""
    import orders_api as api
    state = api.app.state
    before = state.db_path, state.chaos.fail_rate, state.chaos.slow_rate
    state.db_path, state.chaos.fail_rate, state.chaos.slow_rate = str(tmp_path / "orders.db"), 0, 0
    yield api.app
    state.db_path, state.chaos.fail_rate, state.chaos.slow_rate = before


def test_orders_contract_on_the_mock(orders_api):
    from orders_auth import add_client

    async def go():
        login = "contract", add_client(orders_api.state.db_path, "contract", ["orders:read"])
        async with inside(orders_api) as http:
            r = await http.post("/oauth/token", auth=login, data={"grant_type": "client_credentials"})
        headers = {"Authorization": f"Bearer {r.raise_for_status().json()['access_token']}"}
        async with inside(orders_api, "/v1", headers=headers) as http:
            return await ask_orders(http)

    assert asyncio.run(go()) == []


def test_salesforce_contract_on_the_mock():
    from mock_enterprise import app

    async def go():
        async with inside(app) as http:
            return await ask_salesforce(http)

    assert asyncio.run(go()) == []
