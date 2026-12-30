"""The tool loop. Claude asks for a tool, this code decides, runs it and answers.

It knows nothing about orders. The tools come from order_tools.py."""
import asyncio
import json
import logging
import math
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from anthropic import AsyncAnthropic, transform_schema
from anthropic.types import Message, ToolUseBlock
from pydantic import BaseModel, ValidationError

from first_call import MODEL, ClaudeStopped, call_claude_async, cost, log, text_of


# [tool]
class ToolError(Exception):
    """The message goes to Claude. Say what went wrong and what to try next, and nothing internal."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input: type[BaseModel]
    run: Callable[[BaseModel], Awaitable[dict]]

    def definition(self) -> dict:
        return {"name": self.name, "description": self.description, "strict": True,
                "input_schema": transform_schema(self.input)}
# [/tool]


# [run]
@dataclass
class Call:
    """One tool call. error is what Claude was told, or None if it worked."""
    name: str
    input: dict
    error: str | None = None


@dataclass
class Run:
    """What happened, for the log, the tests and the caller."""
    text: str = ""
    turns: int = 0
    dollars: float = 0.0
    calls: list[Call] = field(default_factory=list)

    def count(self, msg: Message) -> None:
        dollars = cost(MODEL, msg.usage)
        self.turns += 1
        self.dollars += math.inf if dollars is None else dollars  # an unknown price must not pass as free


class AgentStopped(Exception):
    """The loop ended without a usable answer. reason says why, run says what happened before."""

    def __init__(self, reason: str, run: Run):
        super().__init__(f"{reason} after {run.turns} turns and {len(run.calls)} tool calls, ${run.dollars:.4f}")
        self.reason, self.run = reason, run
# [/run]


# [limits]
@dataclass(frozen=True)
class Limits:
    turns: int = 8  # requests to Claude
    seconds: float = 60  # for everything
    dollars: float = 0.05  # checked between two requests, so the last one can go over it
    same_call: int = 2  # the same tool with the same input


def check_limits(run: Run, limits: Limits, wanted: list[ToolUseBlock]) -> None:
    """Claude wants another round. May it have one? Runs before the tools do."""
    # TODO step 4: raise AgentStopped with max_turns, max_dollars or repeated_call.
    # A repeated call has the same name and the same input as earlier calls, or as another one in wanted.
# [/limits]


# [run_tool]
TOOL_SECONDS = 15
BROKEN = ("This did not work because of a problem on our side. It does not mean that the data does not exist. "
          "Tell the customer that you could not check it.")


def check_input(tool: Tool, given: dict) -> BaseModel:
    # TODO step 5: check the input with model_validate. For a ValidationError, raise a ToolError that names
    # the field and the problem.
    return tool.input.model_construct(**given)


async def run_tool(tools: dict[str, Tool], block: ToolUseBlock, run: Run) -> dict:
    """Every call gets exactly one result, whatever happens."""
    call = Call(block.name, block.input)
    run.calls.append(call)
    start = time.monotonic()
    # TODO step 5: Claude learns nothing from these errors. Name the available tools if this one does not exist.
    # Pass on the text of a ToolError. For everything else, log the cause and answer BROKEN.
    # A tool may take TOOL_SECONDS at most.
    try:
        tool = tools[block.name]
        content = json.dumps(await tool.run(check_input(tool, block.input)))
    except Exception as e:
        content = call.error = f"Tool failed: {type(e).__name__}"
    log.info("tool name=%s ok=%s seconds=%.1f", block.name, call.error is None, time.monotonic() - start)
    return {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": call.error is not None}
# [/run_tool]


# [loop]
async def loop(client: AsyncAnthropic, system: str, question: str, tools: list[Tool],
               limits: Limits, run: Run, **options) -> None:
    by_name = {tool.name: tool for tool in tools}
    definitions = [tool.definition() for tool in tools]
    messages = [{"role": "user", "content": question}]
    # TODO step 3: this sends one request and ignores what Claude asks for. Make it a loop:
    # end_turn: put the text into run.text and return.
    # tool_use: check_limits(run, limits, wanted), then run_tool() for all wanted blocks at the same time.
    #   Then add two messages: the assistant's content unchanged, and one user message with all results.
    # ClaudeStopped: raise AgentStopped, and run nothing. Only after schema_enforcement_failed, ask again.
    # Count every reply with run.count(), the unusable ones too (e.message).
    msg = await call_claude_async(client, messages, system=system, tools=definitions, **options)
    run.count(msg)
    run.text = text_of(msg)
# [/loop]


# [run_agent]
async def run_agent(client: AsyncAnthropic, system: str, question: str, tools: list[Tool],
                    limits: Limits = Limits(), **options) -> Run:
    """The loop with a clock and a log line. Returns a Run with a complete answer, or raises."""
    # TODO step 4: stop after limits.seconds with AgentStopped("max_seconds", run).
    # Log one line at the end, also after a failure: agent stop=... turns=... calls=... failed=... cost=...
    run = Run()
    await loop(client, system, question, tools, limits, run, **options)
    return run
# [/run_agent]
