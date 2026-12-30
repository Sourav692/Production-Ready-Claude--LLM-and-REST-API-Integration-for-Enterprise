"""orders_mcp.py: the customer comes from the token, and the token is made for this server."""
import asyncio
import time

import httpx
import jwt
import pytest
from mcp import Client

import mcp_tools
import order_tools
import orders_mcp
from agent import BROKEN
from lab_server import running
from orders_api import write_note


def call(server, name, given, token=None, url=None):
    async def go():
        async with asyncio.timeout(20), mcp_tools.connect(url or server.url, token or server.token()) as client:
            return await client.call_tool(name, given)
    return asyncio.run(go())


def text(result) -> str:
    return "".join(part.text for part in result.content)


def status(server, headers) -> int:
    body = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    return httpx.post(server.url, json=body, headers={"Accept": "application/json, text/event-stream", **headers}).status_code


def test_nobody_gets_in_without_a_token(tool_server):
    assert status(tool_server, {}) == 401


@pytest.mark.parametrize("wrong", [{"key": "x" * 40}, {"url": "orders-api"}, {"url": "http://127.0.0.1:1/mcp"}, {"seconds": -10},
                                   {"customer": "admin"}, {"customer": "cust_001 or cust_002"}])
def test_wrong_tokens_are_refused(tool_server, wrong):
    assert status(tool_server, {"Authorization": f"Bearer {tool_server.token(**wrong)}"}) == 401


@pytest.mark.parametrize("claim, value", [("aud", "orders-api"), ("iss", "http://somebody.example")])
def test_our_own_check_needs_no_help(tool_server, claim, value):
    """The MCP package compares the address once more. Our check must be right without it."""
    claims = jwt.decode(tool_server.token(), options={"verify_signature": False}) | {claim: value}
    verifier = orders_mcp.OurTokens(tool_server.key, tool_server.url)
    assert asyncio.run(verifier.verify_token(tool_server.token())).subject == "cust_001"
    assert asyncio.run(verifier.verify_token(jwt.encode(claims, tool_server.key, algorithm="HS256"))) is None


def test_an_unsigned_token_is_refused(tool_server):
    claims = jwt.decode(tool_server.token(), options={"verify_signature": False})
    assert status(tool_server, {"Authorization": f"Bearer {jwt.encode(claims, None, algorithm='none')}"}) == 401


@pytest.mark.parametrize("missing", ["exp", "iss", "aud", "sub", "scope"])
def test_every_claim_is_needed(tool_server, missing):
    claims = jwt.decode(tool_server.token(), options={"verify_signature": False})
    del claims[missing]
    assert status(tool_server, {"Authorization": f"Bearer {jwt.encode(claims, tool_server.key, algorithm='HS256')}"}) == 401


def test_a_token_without_the_scope_is_refused(tool_server):
    assert status(tool_server, {"Authorization": f"Bearer {tool_server.token(scope='orders:list')}"}) == 403


def test_a_refused_token_is_not_logged(tool_server, caplog):
    token = tool_server.token(seconds=-10)
    status(tool_server, {"Authorization": f"Bearer {token}"})
    assert "ExpiredSignatureError" in caplog.text and token not in caplog.text


def test_the_model_cannot_name_a_customer(tool_server):
    async def go():
        async with mcp_tools.connect(tool_server.url, tool_server.token()) as client:
            return (await client.list_tools()).tools
    tools = {tool.name: tool for tool in asyncio.run(go())}
    assert set(tools) == {"get_order", "list_orders"}
    assert list(tools["get_order"].input_schema["properties"]) == ["order_id"]
    assert list(tools["list_orders"].input_schema["properties"]) == ["status"]
    assert tools["get_order"].description == order_tools.GET_ORDER
    assert all(tool.annotations.read_only_hint for tool in tools.values())


def test_a_customer_sees_the_own_order(tool_server):
    result = call(tool_server, "get_order", {"order_id": "ord_0001"})
    assert not result.is_error and result.structured_content["status"] == "shipped"


def test_a_foreign_order_looks_like_a_missing_one(tool_server):
    foreign = call(tool_server, "get_order", {"order_id": "ord_0001"}, tool_server.token("cust_002"))
    missing = call(tool_server, "get_order", {"order_id": "ord_9999"}, tool_server.token("cust_002"))
    assert foreign.is_error and missing.is_error
    assert "list_orders" in text(foreign)  # the agent learns what to do next
    assert text(foreign).replace("ord_0001", "X") == text(missing).replace("ord_9999", "X")


def test_two_customers_at_the_same_time(tool_server):
    async def one(customer):
        async with mcp_tools.connect(tool_server.url, tool_server.token(customer)) as client:
            return str((await client.call_tool("list_orders", {"status": "any"})).structured_content)

    async def go():
        return await asyncio.gather(*(one(f"cust_{i:03}") for i in (1, 2, 1, 2)))

    a, b, c, d = asyncio.run(go())
    assert a == c != b == d


def test_a_wrong_input_is_an_error(tool_server):
    assert call(tool_server, "get_order", {"order_id": "42"}).is_error


def test_personal_data_in_a_note_stays_here(tool_server):
    write_note(tool_server.orders.db_path, "ord_0001", "Mail anna@example.com")
    try:
        result = call(tool_server, "get_order", {"order_id": "ord_0001"})
        assert "EMAIL" in text(result) and "anna@example.com" not in str(result)
    finally:
        write_note(tool_server.orders.db_path, "ord_0001", "")


def test_the_token_of_the_caller_is_not_passed_on_and_the_cause_stays_here():
    """The Orders API gets the login of this server. Its error text does not reach the agent."""
    seen = []

    def answer(request):
        seen.append(request.headers["authorization"])
        return httpx.Response(400, text="secret table orders_v2")

    def orders():
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://orders",
                                 headers={"Authorization": "Bearer login-of-the-server"})

    import socket
    listener = socket.create_server(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{listener.getsockname()[1]}/mcp"
    with running(orders_mcp.build("k" * 40, url, orders).streamable_http_app(), listener):
        result = call(None, "get_order", {"order_id": "ord_0001"}, orders_mcp.make_token("k" * 40, "cust_001", url), url)
    assert result.is_error and BROKEN in text(result) and "secret" not in str(result)
    assert seen == ["Bearer login-of-the-server"]


def test_without_http_nobody_is_logged_in(orders):
    async def go():
        server = orders_mcp.build("k" * 40, orders=lambda: httpx.AsyncClient(base_url="http://127.0.0.1:9"))
        async with Client(server) as client:
            return await client.call_tool("get_order", {"order_id": "ord_0001"})
    result = asyncio.run(go())
    assert result.is_error and "Nobody is logged in" in text(result)


def test_the_token_ends_after_an_hour():
    claims = jwt.decode(orders_mcp.make_token("k" * 40, "cust_001"), options={"verify_signature": False})
    assert 3500 < claims["exp"] - time.time() <= 3600 and claims["aud"] == orders_mcp.URL
