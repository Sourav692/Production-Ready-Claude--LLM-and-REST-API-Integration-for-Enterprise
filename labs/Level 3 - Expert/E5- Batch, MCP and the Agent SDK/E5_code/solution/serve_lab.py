"""The other side of the lab, in one terminal: the mock of Claude (9002), the Orders API and its MCP server (9004).

python serve_lab.py     Ctrl+C stops all. The MCP_KEY must be the same as in your other terminal."""
import logging
import os
import socket
import sys
import time

import mock_claude
import orders_mcp
from lab_server import orders_server, running
from orders_auth import add_client
from token_client import orders_http


def main() -> None:
    key = os.getenv("MCP_KEY", "")
    if len(key) < 32:
        sys.exit("Set MCP_KEY to a random text with at least 32 characters")
    logging.basicConfig(format="%(message)s", level=logging.WARNING)
    try:
        claude, tools = (socket.create_server(("127.0.0.1", port)) for port in (9002, 9004))
    except OSError as e:
        sys.exit(f"Port 9002 or 9004 is taken. Is another lab still running? {e.strerror}")
    with orders_server() as (orders, path):
        os.environ["ORDERS_CLIENT_ID"] = "resolvedesk-tools"  # a login of its own, which may only read
        os.environ["ORDERS_CLIENT_SECRET"] = add_client(path, "resolvedesk-tools", ["orders:read"])
        server = orders_mcp.build(key, orders=lambda: orders_http(orders))
        with running(mock_claude.app, claude), running(server.streamable_http_app(), tools):
            print(f"Claude (mock) on http://127.0.0.1:9002, order tools on {orders_mcp.URL}", flush=True)
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
