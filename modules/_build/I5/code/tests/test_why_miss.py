"""The challenge: say which part of the request has changed, without storing any text."""
import copy
from pathlib import Path

import pytest

import why_miss

if "TODO" in Path(why_miss.__file__).read_text(encoding="utf-8"):
    pytest.skip("the challenge is not solved yet", allow_module_level=True)

from first_call import request
from why_miss import fingerprint, first_change

TOOLS = [{"name": name, "input_schema": {"type": "object", "properties": {}}} for name in ("get_order", "list_orders")]
TALK = [{"role": "user", "content": "one"}, {"role": "assistant", "content": "yes"}, {"role": "user", "content": "two"}]


def body(**changes) -> dict:
    return copy.deepcopy(request(TALK, system="Rules.", tools=TOOLS, cache="conversation") | changes)


def test_the_same_request_twice():
    assert first_change(fingerprint(body()), fingerprint(body())) is None


@pytest.mark.parametrize("change, name", [
    ({"model": "claude-opus-5-6"}, "model"),
    ({"tools": [TOOLS[0], TOOLS[1] | {"description": "new"}]}, "tools.1"),
    ({"tools": TOOLS[::-1]}, "tools.0"),
    ({"system": "Current time: 10:03. Rules."}, "system"),
    ({"output_config": {"effort": "low"}}, "settings"),
    ({"tool_choice": {"type": "none"}}, "settings"),
    ({"messages": [TALK[0], {"role": "assistant", "content": "no"}, TALK[2]]}, "messages.1")])
def test_one_change(change, name):
    assert first_change(fingerprint(body()), fingerprint(body(**change))) == name


def test_the_first_change_counts():
    assert first_change(fingerprint(body()), fingerprint(body(system="New.", tools=TOOLS[::-1]))) == "tools.0"


@pytest.mark.parametrize("before, after", [(TOOLS, TOOLS + [{"name": "refund_order"}]), (TOOLS, TOOLS[:1])])
def test_a_tool_more_or_less(before, after):
    assert first_change(fingerprint(body(tools=before)), fingerprint(body(tools=after))).startswith("tools.")


def test_new_messages_at_the_end_are_fine_and_missing_ones_are_not():
    longer = body(messages=[*TALK, {"role": "assistant", "content": "yes"}, {"role": "user", "content": "three"}])
    assert first_change(fingerprint(body()), fingerprint(longer)) is None
    assert first_change(fingerprint(longer), fingerprint(body())) == "messages.3"


def test_the_mark_is_not_part_of_the_prompt():
    marked = [TALK[0], TALK[1], {"role": "user", "content": [
        {"type": "text", "text": "two", "cache_control": {"type": "ephemeral"}}]}]
    plain = [TALK[0], TALK[1], {"role": "user", "content": [{"type": "text", "text": "two"}]}]
    assert first_change(fingerprint(body(messages=marked)), fingerprint(body(messages=plain))) is None


def test_another_order_of_the_keys_is_a_change():
    turned = [dict(reversed(TOOLS[0].items())), TOOLS[1]]
    assert first_change(fingerprint(body()), fingerprint(body(tools=turned))) == "tools.0"


def test_no_text_of_the_customer_and_the_request_stays_as_it_was():
    asked = body(system="Rules.", messages=[{"role": "user", "content": "My card is 0000-TEST"}])
    before = copy.deepcopy(asked)
    assert "0000-TEST" not in str(fingerprint(asked)) and asked == before


def test_the_answer_of_claude_can_be_part_of_it(claude, mock):
    async def work(client):
        return await client.messages.create(**request(TALK[:1], system="Rules."))
    answer = claude(work)
    talk = [TALK[0], {"role": "assistant", "content": answer.content}, TALK[2]]
    stored = [TALK[0], {"role": "assistant", "content": [block.to_dict() for block in answer.content]}, TALK[2]]
    assert fingerprint(body(messages=talk)) == fingerprint(body(messages=stored))  # an object, or what the database kept
    assert first_change(fingerprint(body(messages=TALK[:1])),
                        fingerprint(request(talk, system="Rules.", tools=TOOLS, cache="conversation"))) is None
