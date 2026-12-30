import asyncio
from typing import Any

from claude_agent_sdk import (ClaudeAgentOptions, ResultMessage,
                              create_sdk_mcp_server, query, tool)


@tool("get_order", "Fetch one order by ID", {"order_id": str})
async def get_order(args: dict[str, Any]) -> dict[str, Any]:
    text = f"Order {args['order_id']}: paid 1200, delivered"
    return {"content": [{"type": "text", "text": text}]}


async def main():
    crm = create_sdk_mcp_server(name="crm", tools=[get_order])
    options = ClaudeAgentOptions(
        mcp_servers={"crm": crm},
        allowed_tools=["mcp__crm__get_order"],
        max_turns=6,
    )
    async for message in query(prompt="Summarise order 42", options=options):
        if isinstance(message, ResultMessage):
            print(message.result)


if __name__ == "__main__":
    asyncio.run(main())
