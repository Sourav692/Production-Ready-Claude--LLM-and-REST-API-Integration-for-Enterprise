import asyncio
import json
import logging

import anthropic
import pytest
from anthropic import AsyncAnthropic
from pydantic import BaseModel, Field

import first_call
import repair
from first_call import Refused, Truncated
from repair import STATS, RepairFailed, check, structured


class Label(BaseModel):
    category: str
    summary: str = Field(max_length=200)


TICKET = "Order ord_0001 was charged twice."


@pytest.fixture(autouse=True)
def fresh():
    STATS.clear()


def run(rules=lambda result: [], **options) -> Label:
    async def go():
        async with AsyncAnthropic(timeout=20, max_retries=2) as client:
            return await structured(client, "Label it.", TICKET, Label, rules, **options)
    return asyncio.run(go())


def numbers(*names):
    return [STATS[name] for name in names]


# Step 5: check and repair
def test_fix_check_returns_place_and_message():
    result, problems = check('{"category": "a"}', Label, lambda r: [])
    assert result is None and problems == ["summary: Field required"]


def test_fix_check_never_quotes_the_answer():
    raw = json.dumps({"category": "a", "summary": "card 0000-TEST " * 50})
    assert "0000-TEST" not in str(check(raw, Label, lambda r: []))
    assert "0000-TEST" not in str(check(raw[:40], Label, lambda r: []))


def test_fix_check_runs_the_rules_on_a_valid_answer():
    assert check('{"category": "a", "summary": "b"}', Label, lambda r: [r.category])[1] == ["a"]


def test_fix_not_needed(mock):
    assert run().category
    assert len(mock.seen) == 1 and numbers("first_try", "repaired", "calls") == [1, 0, 1]
    assert STATS["extra_dollars"] == 0 < STATS["dollars"]


def test_fix_sends_the_exact_problem_once(mock):
    mock.next = ["long_summary"]
    assert len(run().summary) <= 200
    first, second = mock.seen
    assert second["messages"][0] == first["messages"][0]
    assert [m["role"] for m in second["messages"]] == ["user", "assistant", "user"]
    assert second["messages"][1]["content"][0]["type"] == "thinking"  # the answer goes back unchanged
    assert "at most 200 characters" in second["messages"][2]["content"]
    assert second["output_config"] == first["output_config"]
    assert numbers("first_try", "repaired", "calls") == [0, 1, 2]
    assert 0 < STATS["extra_dollars"] < STATS["dollars"]


def test_fix_only_once_and_then_give_up(mock):
    mock.next = ["long_summary"] * 5
    with pytest.raises(RepairFailed, match="200 characters"):
        run()
    assert len(mock.seen) == 2 and numbers("gave_up", "repaired") == [1, 0]


def test_fix_is_logged_without_the_customers_text(mock, caplog):
    caplog.set_level(logging.INFO, "claude")
    mock.next = ["long_summary"]
    run()
    text = " ".join(r.getMessage() for r in caplog.records if r.name == "claude")
    assert "attempt=1" in text and "summary:" in text
    assert "ord_0001" not in text and "wrote a lot" not in text


def test_fix_cost_is_unknown_if_the_price_is(mock, monkeypatch):
    monkeypatch.setattr(repair, "MODEL", "some-new-model")
    run()
    assert STATS["dollars"] != STATS["dollars"]  # only nan is not equal to itself


# Step 6: stop reasons
@pytest.mark.parametrize("limit", [50, 100])  # no JSON at all, and half of it
def test_stop_cut_off_json_is_not_repaired(mock, caplog, limit):
    caplog.set_level(logging.INFO, "claude")
    with pytest.raises(Truncated):
        run(max_tokens=limit)
    assert len(mock.seen) == 1 and numbers("stopped", "calls") == [1, 1]
    assert STATS["dollars"] > 0 and "stop=max_tokens" in caplog.text


def test_stop_refusal_is_not_repaired(mock):
    mock.next = ["refusal"]
    with pytest.raises(Refused):
        run()
    assert len(mock.seen) == 1 and STATS["stopped"] == 1


def test_stop_schema_failure_sends_the_same_request_again(mock):
    mock.next = ["schema_enforcement_failed"]
    assert run().category
    assert mock.seen[0] == mock.seen[1] and numbers("repaired", "calls") == [1, 2]


def test_stop_schema_failure_twice_gives_up(mock):
    mock.next = ["schema_enforcement_failed"] * 5
    with pytest.raises(RepairFailed, match="schema_enforcement_failed"):
        run()
    assert len(mock.seen) == 2


# Supplied in first_call.py and mock_claude.py
def test_async_call_repeats_a_busy_server(mock):
    mock.next = ["529"]
    assert run().category
    assert len(mock.seen) == 2 and STATS["calls"] == 1


def test_async_call_logs_a_failed_request(mock, caplog):
    mock.next = ["400"]
    with pytest.raises(anthropic.BadRequestError):
        run()
    assert "status=400" in caplog.text


def test_async_call_detects_a_web_page(mock):
    mock.next = ["html"]
    with pytest.raises(anthropic.APIConnectionError):
        run()


def test_call_without_a_format_sends_none(mock):
    first_call.ask("Customer was charged twice.")
    assert mock.seen[0]["output_config"] == {"effort": "medium"}


def test_raw_schema_with_a_range_is_refused(mock):
    schema = {"type": "object", "properties": {"n": {"type": "integer", "minimum": 1}},
              "required": ["n"], "additionalProperties": False}
    with pytest.raises(anthropic.BadRequestError, match="minimum"):
        first_call.call_claude([{"role": "user", "content": TICKET}],
                               output_format={"type": "json_schema", "schema": schema})
