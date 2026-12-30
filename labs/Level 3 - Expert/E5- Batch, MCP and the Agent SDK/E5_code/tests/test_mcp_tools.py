"""mcp_tools.py: our own loop uses the tools of an MCP server like its own."""
import asyncio
import json

import pytest
from mcp import Client
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

import mcp_tools
import pins
from agent import ToolError, check_input, run_agent
from order_tools import SYSTEM

BOTH = ("get_order", "list_orders")


def with_tools(server, work, wanted=BOTH):
    async def go():
        async with asyncio.timeout(20), mcp_tools.connect(server.url, server.token()) as client:
            return await work(await mcp_tools.tools_of(client, wanted))
    return asyncio.run(go())


async def same(tools):
    return tools


def test_the_loop_works_with_remote_tools(tool_server, mock, claude):
    async def work(tools):
        from anthropic import AsyncAnthropic
        async with AsyncAnthropic(max_retries=0) as client:
            return await run_agent(client, SYSTEM, "Which was more expensive, ord_0001 or ord_0021?", tools)
    run = with_tools(tool_server, work)
    assert [call.name for call in run.calls] == ["get_order"] * 2 and all(call.error is None for call in run.calls)
    assert "ord_0021 was more expensive" in run.text
    assert [tool["name"] for tool in mock.seen[0]["tools"]] == list(BOTH)
    assert all(tool["strict"] for tool in mock.seen[0]["tools"])


def test_the_model_learns_the_rules_of_the_input(tool_server):
    [tool] = with_tools(tool_server, same, ("get_order",))
    body = tool.definition()
    assert "ord_[0-9]{4}" in json.dumps(body) and body["input_schema"]["additionalProperties"] is False


def test_an_error_of_the_server_is_a_tool_error(tool_server):
    async def work(tools):
        return await tools[0].run(check_input(tools[0], {"order_id": "ord_9999"}))
    with pytest.raises(ToolError, match="ord_9999"):
        with_tools(tool_server, work)


def test_a_wrong_token_is_one_clear_error(tool_server):
    async def go():
        async with mcp_tools.connect(tool_server.url, "x") as client:
            await client.list_tools()
    with pytest.raises(Exception) as e:
        asyncio.run(go())
    assert not isinstance(e.value, BaseExceptionGroup)


def test_only_the_chosen_tools(tool_server):
    assert [tool.name for tool in with_tools(tool_server, same, ("list_orders",))] == ["list_orders"]


def test_a_missing_tool_stops_the_start(tool_server):
    with pytest.raises(LookupError, match="refund_order"):
        with_tools(tool_server, same, ("get_order", "refund_order"))


def test_a_changed_tool_never_reaches_the_model(monkeypatch, caplog):
    monkeypatch.setattr(pins, "usable", lambda lock, offered: (offered[1:], ["changed: get_order"]))

    async def go():
        async with Client(pins.changed()) as client:
            with pytest.raises(LookupError, match="get_order"):
                await mcp_tools.tools_of(client, ("get_order",))
    asyncio.run(go())
    assert "changed: get_order" in caplog.text


@pytest.mark.parametrize("hints, writes", [(None, True), (ToolAnnotations(read_only_hint=False), True),
                                           (ToolAnnotations(read_only_hint=True), False)])
def test_a_tool_writes_unless_it_says_otherwise(hints, writes, monkeypatch):
    server = MCPServer("x")

    @server.tool(annotations=hints)
    def thing() -> dict[str, int]:
        return {"a": 1}

    monkeypatch.setattr(pins, "usable", lambda lock, offered: (offered, []))

    async def go():
        async with Client(server) as client:
            [tool] = await mcp_tools.tools_of(client, ("thing",))
            return tool.writes, await tool.run(check_input(tool, {}))
    assert asyncio.run(go()) == (writes, {"a": 1})
