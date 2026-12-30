"""The order tools as an MCP server, for every agent in the company. It stands in front of the Orders API.

python orders_mcp.py                  serve on http://127.0.0.1:9004/mcp
python orders_mcp.py token cust_001   a token for one customer, for one hour

MCP_KEY signs the tokens. In production, your login service makes them, and this server only checks them.
One server is for one shop: the setting TENANT. Its address is part of each token, so a token of another shop fails."""
import asyncio
import logging
import os
import re
import sys
import time
from contextlib import asynccontextmanager

import jwt
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError as ToolProblem
from mcp.types import ToolAnnotations

from agent import BROKEN, ToolError
from crm_client import CRMClient
from order_tools import GET_ORDER, LIST_ORDERS, GetOrder, ListOrders, OrderId, Status, order_tools
from redact import Redactor
from tenants import current
from token_client import orders_http

log = logging.getLogger("resolvedesk.mcp")
ISSUER = "http://127.0.0.1:9001"
URL = os.getenv("MCP_URL", "http://127.0.0.1:9004/mcp")
SCOPE = "orders:read"


# [token]
def make_token(key: str, customer_id: str, url: str = URL, seconds: int = 3600, scope: str = SCOPE) -> str:
    """The work of a login service. Here, only so that the lab has tokens."""
    now = int(time.time())
    return jwt.encode({"iss": ISSUER, "aud": url, "sub": customer_id, "client_id": "resolvedesk-agents", "scope": scope,
                       "iat": now, "exp": now + seconds}, key, algorithm="HS256")


class OurTokens(TokenVerifier):
    def __init__(self, key: str, url: str):
        self.key, self.url = key, url

    async def verify_token(self, token: str) -> AccessToken | None:
        """None means 401. A token for the Orders API is refused too, because it was not made for this server."""
        try:
            claims = jwt.decode(token, self.key, algorithms=["HS256"], issuer=ISSUER, audience=self.url,
                                options={"require": ["exp", "iss", "aud", "sub", "client_id", "scope"]})
        except jwt.InvalidTokenError as e:
            log.warning("mcp token refused: %s", type(e).__name__)  # the reason, never the token
            return None
        if not re.fullmatch(r"cust_[0-9]{3}", claims["sub"]):
            return None
        return AccessToken(token=token, client_id=claims["client_id"], subject=claims["sub"],
                           scopes=claims["scope"].split(), expires_at=claims["exp"], resource=claims["aud"])
# [/token]


# [server]
def build(key: str, url: str = URL, orders=orders_http) -> MCPServer:
    """orders gives an HTTP client that is logged in to the Orders API with the login of this server."""
    state = {}

    @asynccontextmanager
    async def lifespan(_):
        async with orders() as http:
            state["orders"] = CRMClient(http)
            yield

    server = MCPServer("ResolveDesk Orders", lifespan=lifespan, token_verifier=OurTokens(key, url),
                       auth=AuthSettings(issuer_url=ISSUER, resource_server_url=url, required_scopes=[SCOPE],
                                         validate_token_resource=True))
    reads = ToolAnnotations(read_only_hint=True, open_world_hint=False)

    async def call(name: str, wanted) -> dict:
        caller = get_access_token()  # who is asking comes from the token, never from the input of the tool
        if caller is None:  # no HTTP, no token: for example stdio
            raise ToolProblem("Nobody is logged in.")
        tools = {tool.name: tool for tool in order_tools(state["orders"], caller.subject)}
        try:
            return Redactor().data(await tools[name].run(wanted))
        except ToolError as e:
            raise ToolProblem(str(e)) from None
        except Exception as e:  # the log gets the cause, the agent does not
            log.error("mcp tool failed name=%s cause=%s", name, type(e).__name__)
            raise ToolProblem(BROKEN) from None

    @server.tool(description=GET_ORDER, annotations=reads)
    async def get_order(order_id: OrderId) -> dict[str, object]:
        return await call("get_order", GetOrder(order_id=order_id))

    @server.tool(description=LIST_ORDERS, annotations=reads)
    async def list_orders(status: Status) -> dict[str, object]:
        return await call("list_orders", ListOrders(status=status))

    return server
# [/server]


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s", level=logging.WARNING)
    if len(os.getenv("MCP_KEY", "")) < 32:
        sys.exit("Set MCP_KEY to a random text with at least 32 characters")
    match sys.argv[1:]:
        case []:
            shop = current().name
            print(f"orders tools for {shop} on {URL}", flush=True)
            server = build(os.environ["MCP_KEY"], orders=lambda: orders_http(tenant=shop))
            asyncio.run(server.run_streamable_http_async(port=int(URL.split(":")[2].split("/")[0])))
        case ["token", customer] if re.fullmatch(r"cust_[0-9]{3}", customer):
            print(make_token(os.environ["MCP_KEY"], customer))
        case _:
            sys.exit(__doc__)
