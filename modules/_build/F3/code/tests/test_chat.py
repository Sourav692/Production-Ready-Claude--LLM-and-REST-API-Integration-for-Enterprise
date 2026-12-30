import anthropic
import pytest

from chat import Chat
from first_call import ClaudeStopped, ask


def test_api_forgets(mock):
    ask("Order ord_0001 was charged twice.")
    assert "no order number" in ask("Which order did I ask about?")


def test_chat_remembers(mock):
    chat = Chat()
    chat.send("Order ord_0001 was charged twice.")
    assert "ord_0001" in chat.send("Which order did I ask about?")
    assert [m["role"] for m in mock.seen[1]["messages"]] == ["user", "assistant", "user"]


def test_chat_sends_the_answer_back_unchanged(mock):
    chat = Chat()
    chat.send("Order ord_0001 was charged twice.")
    chat.send("Which order did I ask about?")
    assert [b["type"] for b in mock.seen[1]["messages"][1]["content"]] == ["thinking", "text"]


@pytest.mark.parametrize("event", ["refusal", "400"])
def test_chat_failed_turn_leaves_no_trace(mock, event):
    chat = Chat()
    chat.send("Order ord_0001 was charged twice.")
    before = list(chat.messages)
    mock.next = [event]
    with pytest.raises((ClaudeStopped, anthropic.BadRequestError)):
        chat.send("Which order did I ask about?")
    assert chat.messages == before
    assert "ord_0001" in chat.send("Which order did I ask about?")


def test_chat_two_conversations_stay_apart(mock):
    first, second = Chat(), Chat()
    first.send("Order ord_0001 was charged twice.")
    assert "no order number" in second.send("Which order did I ask about?")


def test_chat_edited_history_is_refused(mock):
    chat = Chat()
    chat.send("Order ord_0001 was charged twice.")
    chat.system = "You are a pirate."
    with pytest.raises(anthropic.BadRequestError, match="different conversation"):
        chat.send("Which order did I ask about?")
