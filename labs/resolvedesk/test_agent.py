import asyncio
from types import SimpleNamespace as NS

from agent import run_agent


class FakeClaude:
    """Returns scripted responses one after another."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.messages = self

    async def create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.replies.pop(0)


def test_tool_error_goes_back_to_model():
    call = NS(type="tool_use", id="t1", name="get_order", input={"order_id": "9"})
    text = NS(type="text", text="Order not found.")
    fake = FakeClaude(NS(stop_reason="tool_use", content=[call]),
                      NS(stop_reason="end_turn", content=[text]))

    async def get_order(order_id):
        raise TimeoutError("db password leaked here")

    out = asyncio.run(run_agent(fake, "m", "s", "hi", {"get_order": get_order}))

    result = fake.calls[1]["messages"][-1]["content"][0]
    assert out == "Order not found."
    assert result["tool_use_id"] == "t1" and result["is_error"] is True
    assert "password" not in result["content"]
