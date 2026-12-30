"""Do the systems that we call still look as we expect? With every commit, this asks our mocks.
Every night, test_live.py asks the real sandboxes, with the same contracts and the same functions."""
import asyncio

import httpx
import pytest

import enterprise
from contracts import JIRA_PAGE, ORDER, ORDERS_PAGE, SALESFORCE_PAGE, SAP_PAGE, SERVICENOW_PAGE, problems


async def ask_orders(http: httpx.AsyncClient) -> list[str]:
    """http is logged in, and its address ends with /v1."""
    page = (await http.get("/orders", params={"limit": 2})).raise_for_status().json()
    if found := problems(ORDERS_PAGE, page):
        return found
    one = (await http.get(f"/orders/{page['data'][0]['id']}")).raise_for_status().json()
    return problems(ORDER, one)


# One small request for each system, for any customer, with the fields that our adapter reads.
ENTERPRISE = {
    "salesforce": (SALESFORCE_PAGE, "/services/data/v68.0/query", {
        "q": "SELECT Id, Subject, Status, IsClosed, ContactEmail FROM Case LIMIT 5"}),
    "servicenow": (SERVICENOW_PAGE, "/api/now/table/incident", {
        "sysparm_fields": "number,short_description,state,active,caller_id", "sysparm_exclude_reference_link": "true",
        "sysparm_limit": 50}),
    "jira": (JIRA_PAGE, "/rest/api/3/search/jql", {
        "jql": 'project = "SUP"', "fields": "summary,status,reporter", "maxResults": 5}),
    "sap": (SAP_PAGE, f"{enterprise.SAP}/A_SalesOrder", {
        "$select": "SalesOrder,PurchaseOrderByCustomer,SoldToParty,OverallSDProcessStatus", "$top": 5}),
}


async def ask_enterprise(name: str, http: httpx.AsyncClient) -> list[str]:
    """http is logged in."""
    contract, path, params = ENTERPRISE[name]
    return problems(contract, (await http.get(path, params=params)).raise_for_status().json())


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


@pytest.mark.parametrize("name", ENTERPRISE)
def test_enterprise_contracts_on_the_mock(name):
    from mock_enterprise import app

    async def go():
        async with inside(app, auth=(f"{name}-user", "lab-only")) as http:
            if name == "salesforce":
                r = await http.post("/services/oauth2/token", data={"grant_type": "client_credentials"})
                http.auth, http.headers["Authorization"] = None, f"Bearer {r.raise_for_status().json()['access_token']}"
            return await ask_enterprise(name, http)

    assert asyncio.run(go()) == []
