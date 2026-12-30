"""The order agent once more, with the loop of the Claude Agent SDK and the tools of orders_mcp.py.

ask() is locked: no files, no shell, no settings of this computer. naive() is how many first versions look.

python agent_sdk_demo.py "Where is ord_0001?"     needs MCP_TOKEN"""
import asyncio
import os
import sys
import tempfile
from contextlib import aclosing
from pathlib import Path

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKError, ResultMessage, ToolResultBlock,
                              SystemMessage, ToolUseBlock, UserMessage, query)

import spend
from agent import AgentStopped, Call, Run
from first_call import MODEL, log
from order_tools import SYSTEM, show
from redact import Redactor, without_links
from tenants import Tenant, current

URL = "http://127.0.0.1:9004/mcp"
TOOLS = ("get_order", "list_orders")
DOLLARS = 0.05
SECONDS = 60


# [options]
def server(url: str, token: str) -> dict:
    return {"orders": {"type": "http", "url": url, "headers": {"Authorization": f"Bearer {token}"}}}


def locked(url: str, token: str, folder: str) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        model=MODEL, system_prompt=SYSTEM, effort="medium",
        tools=[],  # which built-in tools exist: none
        mcp_servers=server(url, token), strict_mcp_config=True,  # these servers and no others
        allowed_tools=[f"mcp__orders__{name}" for name in TOOLS],  # these run without a question
        permission_mode="dontAsk",  # everything else is refused, because nobody is there to answer
        setting_sources=[],  # no settings, hooks or CLAUDE.md of this computer
        verbatim_prompts=True,  # "@file" and "/command" in a question stay plain text
        max_turns=8, max_budget_usd=DOLLARS, cwd=folder,
        env={"CLAUDE_CONFIG_DIR": str(Path(folder, "config")), "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
             "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "CLAUDE_CODE_MAX_RETRIES": "1",
             "ENABLE_TOOL_SEARCH": "false",  # two tools fit into each request
             "CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK": "1"})  # or it goes on with a model that we have not chosen


def naive(url: str, token: str, folder: str) -> ClaudeAgentOptions:
    """Never use this for customers. It looks as if the agent had two tools."""
    return ClaudeAgentOptions(
        model=MODEL, mcp_servers=server(url, token),
        allowed_tools=[f"mcp__orders__{name}" for name in TOOLS], max_turns=8, cwd=folder,
        # only for the lab: leave your own settings alone, and show the mock all tools at once
        env={"CLAUDE_CONFIG_DIR": str(Path(folder, "config")), "ENABLE_TOOL_SEARCH": "false"})
# [/options]


# [ask]
async def ask(question: str, url: str, token: str, db, tenant: Tenant, options=locked, folder: str | None = None) -> Run:
    """A Run like the one of agent.py, or AgentStopped. The money is reserved before, and corrected afterwards."""
    if reason := tenant.refuses(MODEL) or (tenant.geo != "global" and "the SDK has no setting for the place"):
        raise ValueError(f"{tenant.name}: {reason}")
    run, end, calls = Run(), None, {}
    row = spend.reserve(db, tenant.name, MODEL, DOLLARS, tenant.dollars_a_day)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
        try:
            async with asyncio.timeout(SECONDS), aclosing(  # aclosing ends the Claude Code program, even after an error
                    query(prompt=run.mask.redact(question, readers_own=True),
                          options=options(url, token, folder or empty))) as messages:
                async for message in messages:
                    for block in message.content if isinstance(message, (AssistantMessage, UserMessage)) else ():
                        if isinstance(block, ToolUseBlock):
                            calls[block.id] = Call(block.name, block.input)
                            run.calls.append(calls[block.id])
                        elif isinstance(block, ToolResultBlock):
                            calls[block.tool_use_id].error = str(block.content) if block.is_error else None
                    if isinstance(message, SystemMessage) and message.subtype == "init":
                        if [s["status"] for s in message.data["mcp_servers"]] != ["connected"]:
                            raise AgentStopped("no tools", run)  # the SDK would go on, and answer without them
                    if isinstance(message, ResultMessage):
                        end = message
        except TimeoutError:
            raise AgentStopped("max_seconds", run) from None
        except ClaudeSDKError as e:  # after a bad end, the SDK raises too. We have seen the end already
            log.error("agent sdk failed error=%s", type(e).__name__)
    if end is None:
        raise AgentStopped("no result", run)
    run.turns, run.dollars, run.model = end.num_turns, end.total_cost_usd or 0.0, MODEL
    if end.total_cost_usd is not None:
        spend.settle(db, row, run.dollars)  # an estimate of the SDK, not the bill
    if end.subtype != "success":  # such as error_max_turns and error_max_budget_usd
        raise AgentStopped(end.subtype, run)
    if end.is_error or end.stop_reason != "end_turn" or not end.result:  # "success" is not enough
        raise AgentStopped("refusal" if end.stop_reason == "refusal" else "api error", run)
    run.text = run.mask.restore(without_links(end.result))
    return run
# [/ask]


async def main(question: str) -> None:
    """python agent_sdk_demo.py "Where is ord_0001?" with the settings MCP_TOKEN and perhaps MCP_URL"""
    with spend.connect() as db:
        run = await ask(question, os.getenv("MCP_URL", URL), os.environ["MCP_TOKEN"], db, current())
        show(run)
        print(run.text)


if __name__ == "__main__":
    if len(sys.argv) != 2 or not os.getenv("MCP_TOKEN"):
        sys.exit(main.__doc__)
    try:
        asyncio.run(main(sys.argv[1]))
    except (AgentStopped, ValueError, spend.OverBudget) as e:
        sys.exit(f"Stopped: {e}")
