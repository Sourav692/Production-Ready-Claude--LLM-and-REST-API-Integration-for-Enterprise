import asyncio
import json
from pathlib import Path

import anthropic
import pytest
from anthropic import AsyncAnthropic, transform_schema
from pydantic import ValidationError

import triage as module
from triage import SYSTEM, Category, Triage, TriageError, rules, triage

TICKET = "Order ord_0001 was charged twice."


def run(text: str) -> Triage:
    async def go():
        async with AsyncAnthropic(timeout=20, max_retries=2) as client:
            return await triage(client, text)
    return asyncio.run(go())


def made(**changes) -> Triage:
    good = {"category": "billing", "priority": 2, "order_id": None, "summary": "Charged twice.", "needs_human": False}
    return Triage.model_validate(good | changes)


# Step 3: the schema
def test_schema_lists_every_allowed_value():
    schema = transform_schema(Triage)
    text = json.dumps(schema)
    assert '["billing", "technical", "account", "other"]' in text
    assert schema["properties"]["priority"]["enum"] == [1, 2, 3, 4]


def test_schema_has_only_required_fields_and_null_for_a_missing_order():
    schema = transform_schema(Triage)
    assert set(schema["required"]) == {"category", "priority", "order_id", "summary", "needs_human"}
    assert {"type": "null"} in schema["properties"]["order_id"]["anyOf"]


@pytest.mark.parametrize("wrong", [{"category": "Billing"}, {"priority": 0}, {"priority": "high"}, {"summary": "x" * 201}])
def test_schema_refuses_wrong_values(wrong):
    with pytest.raises(ValidationError):
        made(**wrong)


def test_schema_is_sent_with_the_request(mock):
    result = run(TICKET)
    assert (result.category, result.priority, result.order_id) == (Category.billing, 2, "ord_0001")
    sent = mock.seen[0]["output_config"]
    assert sent["format"] == {"type": "json_schema", "schema": transform_schema(Triage)}


# Step 4: instructions and rules
def test_rule_needs_human_is_explained_in_the_prompt():
    assert "needs_human is true" in SYSTEM and "other" in SYSTEM


def test_rule_a_person_never_gets_priority_4():
    assert "priority" in rules(made(needs_human=True, priority=4), TICKET)[0]
    assert rules(made(needs_human=True, priority=3), TICKET) == []
    assert rules(made(priority=4), TICKET) == []


@pytest.mark.parametrize("order, problems", [("ord_0001", 0), (None, 0), ("ord_9999", 1), ("ord_000", 1), ("", 1)])
def test_rule_the_order_must_be_in_the_ticket(order, problems):
    assert len(rules(made(order_id=order), TICKET)) == problems


def test_rule_messages_never_quote_the_ticket():
    problems = rules(made(order_id="ord_7777", needs_human=True, priority=4), "secret-word")
    assert len(problems) == 2 and "ord_7777" not in str(problems) and "secret-word" not in str(problems)


# Step 6: every ticket gives labels or a TriageError
@pytest.mark.parametrize("event", ["refusal", "model_context_window_exceeded", "empty"])
def test_stop_becomes_a_triage_error_without_a_second_call(mock, event):
    mock.next = [event]
    with pytest.raises(TriageError, match="request_id=req_mock_"):
        run(TICKET)
    assert len(mock.seen) == 1


def test_stop_after_one_failed_repair(mock):
    mock.next = ["bad_rule"] * 5
    with pytest.raises(TriageError, match="priority"):
        run(TICKET)
    assert len(mock.seen) == 2


@pytest.mark.parametrize("text", ["", " \n "])
def test_stop_before_the_call_if_the_ticket_is_empty(mock, text):
    with pytest.raises(TriageError):
        run(text)
    assert mock.seen == []


def test_stop_does_not_hide_an_api_failure(mock):
    mock.next = ["400"]
    with pytest.raises(anthropic.BadRequestError):
        run(TICKET)


# Step 7: the sample tickets
def test_all_sample_tickets_give_labels_or_an_error(mock):
    path = Path(module.__file__).with_name("tickets.jsonl")
    tickets = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(tickets) == 20
    failed = []
    for ticket in tickets:
        Triage.model_validate({"order_id": None, "summary": "x"} | {k: v for k, v in ticket.items() if k not in ("id", "text")})
        try:
            run(ticket["text"])
        except TriageError:
            failed.append(ticket["id"])
    assert failed == [16]
