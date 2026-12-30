"""Step 5: a new conversation when the old one is too long."""
import pytest

import context_budget
from context_budget import SUMMARISE, LongChat, TooLong, fit_context, order_ids, size
from first_call import ClaudeStopped, Truncated

RULES = "You help our support staff. Answer briefly."
TOOLS = [{"name": "get_order", "description": "Look up one order. " * 40, "input_schema": {"type": "object"}}]
FILL = "The customer has written a long story about the weather. " * 20  # about 290 tokens


def talk(turns: int, first: str = "It is about order ord_0001.") -> list[dict]:
    messages = []
    for n in range(turns):
        messages += [{"role": "user", "content": first if n == 0 else f"Question {n}. {FILL}"},
                     {"role": "assistant", "content": f"Answer {n}. Perhaps you mean ord_7777."}]
    return messages


def ask(text: str) -> dict:
    return {"role": "user", "content": text}


@pytest.fixture
def fit(claude):
    return lambda messages, limit, **options: claude(
        lambda client: fit_context(client, RULES, messages, limit, **options))


def test_fit_leaves_a_short_conversation_alone(fit, mock):
    messages = [*talk(2), ask("And now?")]
    assert fit(messages, 5000) is messages
    assert not mock.seen  # counting is free, and nobody asked Claude


def test_fit_at_exactly_the_limit(fit, claude, mock):
    messages = [*talk(3), ask("And now?")]
    tokens = claude(lambda client: size(client, RULES, messages))
    assert fit(messages, tokens) is messages
    assert fit(messages, tokens - 1) is not messages


def test_fit_starts_again_with_summary_orders_and_question(fit, mock):
    messages = [*talk(6), ask("May I pay INR 900 for ord_0021?")]
    [fresh] = fit(messages, 1000)
    notes, question = fresh["content"]
    assert fresh["role"] == "user" and "We gave general advice" in notes["text"]
    assert notes["text"].endswith("copied by our software: ord_0001")  # only from the customer, and only from the history
    assert question == {"type": "text", "text": "May I pay INR 900 for ord_0021?"}
    [body] = mock.seen
    assert body["messages"] == [*talk(6), ask(SUMMARISE)]  # the history as it was, and the latest question not yet
    assert body["system"][0]["text"] == RULES and body["cache_control"]


def test_fit_keeps_the_orders_through_several_summaries(fit):
    once = fit([*talk(6), ask("What about ord_0021?")], 1000)
    again = fit([*once, {"role": "assistant", "content": "Yes."}, *talk(6, "Next."), ask("Thanks.")], 1000)
    assert "ord_0001, ord_0021" in again[0]["content"][0]["text"]


def test_fit_keeps_other_blocks_of_the_question(fit):
    latest = {"role": "user", "content": [{"type": "text", "text": "See this."}, {"type": "text", "text": "And that."}]}
    [fresh] = fit([*talk(6), latest], 1000)
    assert fresh["content"][1:] == latest["content"]


def test_fit_refuses_while_a_tool_call_is_open(fit, mock):
    messages = [ask("ord_0001?"), {"role": "assistant", "content": [
        {"type": "tool_use", "id": "toolu_1", "name": "get_order", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "{}"}]}]
    for limit in (10, 100_000):
        with pytest.raises(ValueError, match="open"):
            fit(messages, limit, tools=TOOLS)
    assert not mock.seen


@pytest.mark.parametrize("history", [0, 3])
def test_fit_does_not_pay_if_the_question_is_too_long(fit, mock, history):
    with pytest.raises(TooLong):
        fit([*talk(history), ask(FILL * 10)], 1000)
    assert not mock.seen


def test_fit_does_not_pay_if_the_tools_leave_no_room(fit, claude, mock):
    latest = ask("And now?")
    alone = claude(lambda client: size(client, RULES, [latest], TOOLS))
    with pytest.raises(TooLong):
        fit([*talk(3), latest], alone - 1, tools=TOOLS)
    assert not mock.seen


@pytest.mark.parametrize("tools, limit", [(None, 1000), (TOOLS, 1500)])
def test_fit_checks_its_own_result(fit, monkeypatch, tools, limit):
    messages = [*talk(6), ask(FILL * 3)]
    monkeypatch.setattr(context_budget, "text_of", lambda msg: FILL)  # the summary is long too
    with pytest.raises(TooLong, match="summary"):
        fit(messages, limit, tools=tools)


def test_fit_counts_and_sends_the_tools(fit, claude, mock):
    messages = [*talk(3), ask("And now?")]
    without = claude(lambda client: size(client, RULES, messages))
    assert claude(lambda client: size(client, RULES, messages, TOOLS)) > without + 285
    assert len(fit(messages, without + 100, tools=TOOLS)) == 1
    assert mock.seen[0]["tools"] == TOOLS


@pytest.mark.parametrize("event, kind", [("model_context_window_exceeded", Truncated), ("bad_input", ClaudeStopped),
                                         ("refusal", ClaudeStopped)])
def test_fit_uses_only_a_complete_summary(fit, mock, event, kind):
    mock.next = [event]
    with pytest.raises(kind):
        fit([*talk(6), ask("And now?")], 1000, tools=TOOLS)


def test_ids_come_in_order_and_once():
    messages = [ask("ord_0002 and ord_0001"), {"role": "assistant", "content": "ord_0009"},
                {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a", "content": "ord_0008"},
                                             {"type": "text", "text": "ord_0002, not ord_12345"}]}]
    assert order_ids(messages) == ["ord_0002", "ord_0001"]


def chat(claude, limit: int, turns: int, last: str = "Which order did I ask about?") -> tuple[LongChat, str]:
    async def work(client):
        talking = LongChat(client, RULES, limit)
        for n in range(turns):
            answer = await talking.send("It is about order ord_0001." if n == 0 else last if n == turns - 1 else FILL)
        return talking, answer
    return claude(work)


def test_chat_only_adds_to_the_end(claude, mock):
    chat(claude, 100_000, 4)
    bodies = [body["messages"] for body in mock.seen]
    assert len(bodies) == 4 and all(new[:len(old)] == old for old, new in zip(bodies, bodies[1:]))
    assert bodies[0] == [ask("It is about order ord_0001.")] and all(body["cache_control"] for body in mock.seen)


def test_chat_knows_the_order_after_a_summary(claude, mock):
    talking, answer = chat(claude, 1500, 12)
    assert "ord_0001" in answer and len(mock.seen) > 12  # at least one summary
    assert len(talking.messages) < 12


def test_chat_goes_on_without_a_summary(claude, mock):
    async def work(client):
        talking = LongChat(client, RULES, 900)
        for text in ("It is about order ord_0001.", FILL, FILL):
            await talking.send(text)
        mock.next = ["529"]
        return await talking.send("Which order did I ask about?"), talking
    answer, talking = claude(work)
    assert "ord_0001" in answer and len(talking.messages) == 8  # nothing was replaced


def test_chat_stays_as_it_was_after_a_failure(claude, mock):
    async def work(client):
        talking = LongChat(client, RULES, 1000)
        await talking.send("It is about order ord_0001.")
        before = list(talking.messages)
        with pytest.raises(TooLong):
            await talking.send(FILL * 10)
        mock.next = ["refusal"]
        with pytest.raises(ClaudeStopped):
            await talking.send("And now?")
        return before == talking.messages
    assert claude(work)
