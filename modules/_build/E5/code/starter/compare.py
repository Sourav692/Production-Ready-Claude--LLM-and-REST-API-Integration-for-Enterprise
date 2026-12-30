"""One question, three ways: our loop with our tools, our loop with the MCP server, the Agent SDK with the MCP server.

python compare.py "Which was more expensive, ord_0001 or ord_0021?"

Everything runs against mocks inside this program. The mock always gives good answers, so compare the effort, not the quality."""
import asyncio
import json
import logging
import os
import sys
import time

import agent_sdk_demo
import gateway
import mcp_tools
import mock_claude
import orders_mcp
from agent import run_agent
from crm_client import CRMClient
from first_call import log
from lab_server import orders_server, orders_tools, running
from order_tools import SYSTEM, ask
from tenants import current
from token_client import orders_http

KEY = "only-for-this-lab-" + "0" * 20
CUSTOMER = "cust_001"
QUESTION = "Which was more expensive, ord_0001 or ord_0021?"


# [ways]
async def compare(question: str, orders: str, url: str) -> None:
    token = orders_mcp.make_token(KEY, CUSTOMER, url)
    async with gateway.connect() as gate:

        async def own_tools():
            async with orders_http(orders) as http:
                return await ask(gate, CRMClient(http), CUSTOMER, question)

        async def own_loop():
            async with mcp_tools.connect(url, token) as server:
                tools = await mcp_tools.tools_of(server, mcp_tools.WANTED)
                return await run_agent(gate, SYSTEM, question, tools, prompt="orders")

        async def sdk():
            return await agent_sdk_demo.ask(question, url, token, gate.db, current())

        print(f"{'':<24} requests   sent    tool calls   cost        seconds")
        for name, way in (("own loop, own tools", own_tools), ("own loop, MCP server", own_loop), ("Agent SDK, MCP server", sdk)):
            seen, start = len(mock_claude.app.state.seen), time.monotonic()
            run = await way()
            seconds, sent = time.monotonic() - start, mock_claude.app.state.seen[seen:]
            size = sum(len(json.dumps(body)) for body in sent) / 1000
            print(f"{name:<24} {len(sent):>8} {size:>6.1f} KB {len(run.calls):>8}     ${run.dollars:.6f} {seconds:>9.1f}")
            print(f"  {run.text}")
# [/ways]


def lab(work) -> None:
    """Starts all mocks, and gives the addresses of the Orders API and of the MCP server to work."""
    logging.basicConfig(format="%(message)s")
    log.setLevel(logging.ERROR)
    logging.getLogger("mcp").setLevel(logging.ERROR)
    mock_claude.app.state.quiet = True
    os.environ |= {"ANTHROPIC_API_KEY": "not-a-real-key", "SPEND_DB": ":memory:"}
    with running(mock_claude.app) as claude, orders_server() as (orders, path), orders_tools(orders, KEY) as url:
        os.environ["ANTHROPIC_BASE_URL"] = claude
        asyncio.run(work(orders, url, path))


if __name__ == "__main__":
    lab(lambda orders, url, _: compare(sys.argv[1] if sys.argv[1:] else QUESTION, orders, url))
