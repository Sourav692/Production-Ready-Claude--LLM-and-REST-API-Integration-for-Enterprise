"""The rules of the cache, as our mock knows them. These tests pass from the start. Read them: they are the lesson."""
import json
import time

import anthropic
import pytest

LONG = "The customer can return the item. " * 100  # 3,400 characters, more than 512 tokens
MARK = {"cache_control": {"type": "ephemeral"}}
MARK_1H = {"cache_control": {"type": "ephemeral", "ttl": "1h"}}


def text(content: str, **more) -> dict:
    return {"type": "text", "text": content} | more


@pytest.fixture
def send(claude, mock):
    """Sends a request and gives (full price, written, read)."""
    def go(messages="Hello", system=None, **more):
        messages = [{"role": "user", "content": messages}] if isinstance(messages, (str, list)) and (
            isinstance(messages, str) or "role" not in messages[0]) else messages
        body = {"model": "claude-sonnet-5-6", "max_tokens": 4096, "messages": messages,
                "system": system or [text(LONG, **MARK)]} | more
        usage = claude(lambda client: client.messages.create(**body)).usage
        return usage.input_tokens, usage.cache_creation_input_tokens, usage.cache_read_input_tokens
    return go


def test_the_first_request_writes_and_the_second_one_reads(send):
    full, written, read = send("Hello")
    assert (written > 800, read) == (True, 0)
    assert send("Another question") == (full + 3, 0, written)


def test_one_changed_letter_before_the_mark(send):
    send()
    assert send(system=[text("X" + LONG, **MARK)])[2] == 0


def test_a_short_prompt_is_not_cached_and_there_is_no_error(send):
    short = [text("Answer in one sentence.", **MARK)]
    assert send(system=short)[1:] == send(system=short)[1:] == (0, 0)


def test_a_mark_only_on_the_last_block_never_hits_if_that_block_changes(send):
    plain = [text(LONG)]
    assert send("Question one", system=plain, **MARK)[1] > 800
    assert send("Question two", system=plain, **MARK)[2] == 0


def test_a_growing_conversation_is_found_again(send):
    first = [{"role": "user", "content": "one"}]
    written = send(first, **MARK)[1]
    longer = [*first, {"role": "assistant", "content": "yes"}, {"role": "user", "content": "two"}]
    assert send(longer, **MARK)[2] == written


def test_nobody_looks_back_more_than_20_blocks(send):
    plain = [text(LONG)]
    send([text("block 0")], system=plain, **MARK)
    many = [text(f"block {i}") for i in range(21)]
    assert send(many[:20], system=plain, **MARK)[2] > 800
    send([text("start")], system=plain, **MARK)
    assert send([text("start"), *many[1:]], system=plain, **MARK)[2] == 0


def test_an_entry_ends_and_every_read_starts_its_time_again(send, mock):
    mock.cache_seconds = 0.6
    send()
    for _ in range(3):
        time.sleep(0.35)
        assert send()[2] > 800  # more than 0.6 seconds after the first one
    time.sleep(0.8)
    assert send()[2] == 0


def test_one_hour_costs_more_and_lives_longer(claude, mock):
    mock.cache_seconds = 0.3
    body = {"model": "claude-sonnet-5-6", "max_tokens": 4096, "messages": [{"role": "user", "content": "Hello"}],
            "system": [text(LONG, **MARK_1H)]}
    first = claude(lambda client: client.messages.create(**body)).usage
    assert first.cache_creation.ephemeral_1h_input_tokens == first.cache_creation_input_tokens > 800
    time.sleep(0.6)
    assert claude(lambda client: client.messages.create(**body)).usage.cache_read_input_tokens > 800


@pytest.mark.parametrize("change, kept", [
    ({"output_config": {"effort": "low"}}, True),  # reaches the messages. On some real models, it reaches everything
    ({"model": "claude-opus-5-6"}, False),
    ({"tools": [{"name": "help", "input_schema": {"type": "object"}}]}, False)])
def test_what_else_belongs_to_the_prefix(send, change, kept):
    send()
    assert (send(**change)[2] > 800) is kept


def test_too_many_marks(send):
    with pytest.raises(anthropic.BadRequestError, match="maximum of 4"):
        send(system=[text(LONG, **MARK)] * 5)


def test_counting_ignores_the_cache(claude, mock):
    body = {"model": "claude-sonnet-5-6", "messages": [{"role": "user", "content": "Hello"}]}
    plain = claude(lambda client: client.messages.count_tokens(system=LONG, **body)).input_tokens
    marked = claude(lambda client: client.messages.count_tokens(system=[text(LONG, **MARK)], **body)).input_tokens
    assert plain == marked > 800 and not mock.seen and json.dumps(sorted(mock.cache)) == "[]"
