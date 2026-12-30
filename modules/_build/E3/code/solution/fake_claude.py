"""A client that plays a script. No network, no server, no key, and an answer in microseconds.

    claude = FakeClaude(wants(("get_order", {"order_id": "ord_0001"})), says("It is on its way."))

It checks nothing. mock_claude.py knows the rules of the API, and this one does whatever you say."""
from anthropic.types import Message


def message(content: list[dict], stop: str) -> Message:
    """A real Message of the SDK, because our code asks for one."""
    msg = Message.model_validate({
        "id": "msg_fake", "type": "message", "role": "assistant", "model": "claude-sonnet-5-6", "content": content,
        "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 20}})
    msg._request_id = "req_fake"
    return msg


def says(text: str, stop: str = "end_turn") -> Message:
    return message([{"type": "text", "text": text}], stop)


def wants(*calls: tuple[str, dict], stop: str = "tool_use") -> Message:
    """Claude asks for tools. The IDs are call_1, call_2 and so on."""
    return message([{"type": "tool_use", "id": f"call_{n}", "name": name, "input": given}
                    for n, (name, given) in enumerate(calls, 1)], stop)


class FakeClaude:
    """Gives the replies one after another. An exception in the list is raised. requests holds what was sent."""

    def __init__(self, *replies: Message | Exception):
        self.replies, self.requests = list(replies), []
        self.messages = self  # so that client.messages.create() works

    async def create(self, **body) -> Message:
        self.requests.append({**body, "messages": list(body["messages"])})  # a copy: the loop adds to its list
        assert self.replies, "the code sent one request more than the script has"
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
