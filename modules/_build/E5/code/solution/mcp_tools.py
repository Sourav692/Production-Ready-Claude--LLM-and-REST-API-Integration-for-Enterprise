"""Tools of an MCP server for our own loop in agent.py. The loop does not notice a difference.

python mcp_tools.py "Where is ord_0001?"     needs MCP_TOKEN"""
import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx2
from anthropic import transform_schema
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from pydantic import RootModel

import gateway
import pins
from agent import AgentStopped, Tool, ToolError, log, run_agent
from order_tools import SYSTEM, show

URL = "http://127.0.0.1:9004/mcp"
WANTED = ("get_order", "list_orders")


class Anything(RootModel[dict]):
    """We pass the input on. The server knows the rules and checks it."""


# [remote]
@dataclass(frozen=True)
class RemoteTool(Tool):
    schema: dict | None = None

    def definition(self) -> dict:
        return {"name": self.name, "description": self.description, "strict": True, "input_schema": transform_schema(self.schema)}


def remote_tool(server: Client, offered) -> RemoteTool:
    async def run(wanted: Anything) -> dict:
        result = await server.call_tool(offered.name, wanted.root)
        if result.is_error:
            raise ToolError("".join(part.text for part in result.content if part.type == "text"))
        return result.structured_content

    hints = offered.annotations
    return RemoteTool(offered.name, offered.description or "", Anything, run,
                      writes=not (hints and hints.read_only_hint), schema=offered.input_schema)
# [/remote]


# [connect]
async def tools_of(server: Client, wanted: tuple[str, ...]) -> list[RemoteTool]:
    """Only the tools that we have chosen. The server may offer more tomorrow, and our agent does not get them."""
    good, problems = pins.usable(pins.read(), (await server.list_tools()).tools)
    if problems:
        log.error("mcp tools not as expected: %s", problems)
    offered = {tool.name: tool for tool in good}
    if missing := [name for name in wanted if name not in offered]:
        raise LookupError(f"no usable tool {missing}")
    return [remote_tool(server, offered[name]) for name in wanted]


@asynccontextmanager
async def connect(url: str, token: str) -> AsyncIterator[Client]:
    try:
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=10) as http:
            async with Client(streamable_http_client(url, http_client=http)) as server:
                yield server
    except BaseExceptionGroup as e:  # the MCP client packs every error of our own code into a group
        while isinstance(e, BaseExceptionGroup) and len(e.exceptions) == 1:
            e = e.exceptions[0]
        raise e from None
# [/connect]


async def main(question: str) -> None:
    """python mcp_tools.py "Where is ord_0001?" with the settings MCP_TOKEN and perhaps MCP_URL"""
    async with gateway.connect() as gate, connect(os.getenv("MCP_URL", URL), os.environ["MCP_TOKEN"]) as server:
        run = await run_agent(gate, SYSTEM, question, await tools_of(server, WANTED), prompt="orders")
        show(run)
        print(run.text)


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    if len(sys.argv) != 2 or not os.getenv("MCP_TOKEN"):
        sys.exit(main.__doc__)
    try:
        asyncio.run(main(sys.argv[1]))
    except (AgentStopped, LookupError) as e:
        sys.exit(f"Stopped: {e}")
    except Exception as e:  # the MCP package has many kinds of errors for a server that says no
        sys.exit(f"The order tools do not answer: {type(e).__name__}")
