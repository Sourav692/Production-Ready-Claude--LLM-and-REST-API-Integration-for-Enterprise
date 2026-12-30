"""Challenge: the same agent on the SDK's tool runner."""
import asyncio
import json

from anthropic import AsyncAnthropic, beta_async_tool
from anthropic.lib.tools import ToolError as SdkToolError

from agent import BROKEN, TOOL_SECONDS, AgentStopped, Call, Limits, Run, Tool, ToolError, check_input, check_limits
from crm_client import CRMClient
from first_call import ClaudeStopped, finished, log, record, request, text_of
from order_tools import SYSTEM, order_tools


def for_runner(tool: Tool, run: Run):
    """The runner tells Claude the text of any exception. So only a ToolError may leave this function."""
    async def call(**given) -> str:
        entry = Call(tool.name, given)
        run.calls.append(entry)
        try:
            async with asyncio.timeout(TOOL_SECONDS):
                return json.dumps(await tool.run(check_input(tool, given)), ensure_ascii=False)
        except ToolError as e:
            entry.error = str(e)
        except Exception as e:
            log.error("tool failed name=%s cause=%r", tool.name, e)
            entry.error = BROKEN
        raise SdkToolError(entry.error)

    shape = tool.definition()
    return beta_async_tool(call, name=tool.name, description=tool.description,
                           input_schema=shape["input_schema"], strict=True)


async def ask(client: AsyncAnthropic, orders: CRMClient, customer_id: str, question: str,
              limits: Limits = Limits()) -> Run:
    run = Run()
    options = request([{"role": "user", "content": question}], system=SYSTEM)
    options["tools"] = [for_runner(tool, run) for tool in order_tools(orders, customer_id)]
    runner = client.beta.messages.tool_runner(**options, thread=False)  # this code keeps the history, not the server
    try:
        async with asyncio.timeout(limits.seconds) as clock:
            async for msg in runner:
                record(msg, 0)
                run.count(msg)
                finished(msg)
                if msg.stop_reason == "tool_use":  # the tools run after this block, so stopping here prevents them
                    check_limits(run, limits, [b for b in msg.content if b.type == "tool_use"])
    except TimeoutError:
        if not clock.expired():
            raise
        raise AgentStopped("max_seconds", run) from None
    except ClaudeStopped as e:
        raise AgentStopped(e.reason, run) from e
    finally:
        await runner.close()
    run.text = text_of(msg)
    return run
