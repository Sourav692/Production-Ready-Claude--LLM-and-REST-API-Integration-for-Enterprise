import logging

import anthropic
import pytest
from anthropic.types import Usage

import first_call
from first_call import ClaudeStopped, Refused, Truncated, ask, call_claude, cost, explain, price

QUESTION = "Customer was charged twice."


@pytest.fixture
def lines(caplog):
    caplog.set_level(logging.INFO, "claude")
    return lambda: [r.getMessage() for r in caplog.records if r.name == "claude"]


def test_answer_is_the_text_and_not_the_first_block(mock):
    assert ask(QUESTION).startswith("First check")


def test_request_carries_the_settings(mock):
    ask(QUESTION, effort="low", max_tokens=900, system="Be brief.")
    sent = mock.seen[0]
    assert (sent["output_config"], sent["max_tokens"], sent["system"]) == ({"effort": "low"}, 900, "Be brief.")


# Step 3: stop reasons
@pytest.mark.parametrize("limit", [50, 110])  # no answer at all, and half an answer
def test_stop_at_max_tokens_is_an_error(mock, limit):
    with pytest.raises(Truncated) as e:
        ask(QUESTION, max_tokens=limit)
    assert e.value.reason == "max_tokens"


@pytest.mark.parametrize("event, kind", [("refusal", Refused), ("model_context_window_exceeded", Truncated),
                                         ("pause_turn", ClaudeStopped), ("empty", ClaudeStopped)])
def test_stop_other_reasons_are_errors(mock, event, kind):
    mock.next = [event]
    with pytest.raises(kind) as e:
        ask(QUESTION)
    assert type(e.value) is kind and event.split("_")[0] in e.value.reason
    assert e.value.message._request_id in str(e.value)
    assert len(mock.seen) == 1  # an answer is never retried, only a failed request


# Step 4: one log line per call, with its cost
def test_log_has_id_reason_tokens_and_cost(mock, lines):
    ask(QUESTION, effort="low")
    [line] = lines()
    for part in ("request_id=req_mock_", "stop=end_turn", "thinking=15", "out=67", "in=20", "cost=$0.000710"):
        assert part in line


def test_log_a_cut_off_answer_too(mock, lines):
    with pytest.raises(ClaudeStopped):
        ask(QUESTION, max_tokens=50)
    assert "stop=max_tokens" in lines()[0] and "out=50" in lines()[0]


def test_log_a_failed_request(mock, lines):
    mock.next = ["400"]
    with pytest.raises(anthropic.BadRequestError) as e:
        ask(QUESTION)
    [line] = lines()
    assert "status=400" in line and f"request_id={e.value.request_id}" in line


def test_log_never_holds_the_customers_text(mock, lines):
    ask("My card is 0000-TEST and I was charged twice.")
    assert "0000-TEST" not in " ".join(lines())


@pytest.mark.parametrize("model, tokens, dollars", [
    ("claude-sonnet-5-6", (1_000_000, 100_000), 3.00),
    ("claude-opus-5-6", (1_000_000, 100_000), 6.00),
    ("claude-haiku-5-5", (100_000, 10_000), 0.015),
    ("claude-haiku-5-5", (100_001, 10_000), 0.0750005),  # the long prompt price
    ("some-new-model", (10, 10), None)])
def test_log_price(model, tokens, dollars):
    assert price(model, *tokens) == (None if dollars is None else pytest.approx(dollars))


def test_log_cached_tokens_have_no_price_yet():
    assert cost("claude-sonnet-5-6", Usage(input_tokens=10, output_tokens=10, cache_read_input_tokens=5)) is None


# Step 6: failures
@pytest.mark.parametrize("status", ["429", "529"])
def test_failure_that_passes_is_hidden_by_the_sdk(mock, status):
    mock.next = [status]
    assert ask(QUESTION)
    assert len(mock.seen) == 2


def test_failure_that_stays_gives_up_after_three_attempts(mock):
    mock.next = ["529"] * 5
    with pytest.raises(anthropic.OverloadedError) as e:
        ask(QUESTION)
    assert len(mock.seen) == 3
    assert "try again" in explain(e.value)


@pytest.mark.parametrize("status", ["400", "401", "403"])
def test_failure_of_ours_is_not_retried(mock, status):
    mock.next = [status]
    with pytest.raises(anthropic.APIStatusError) as e:
        ask(QUESTION)
    assert len(mock.seen) == 1
    assert "our side" in explain(e.value)


def test_failure_timeout(mock, monkeypatch):
    monkeypatch.setattr(first_call, "client", first_call.client.with_options(timeout=0.2, max_retries=1))
    mock.next = ["slow", "slow"]
    with pytest.raises(anthropic.APITimeoutError) as e:
        ask(QUESTION)
    assert len(mock.seen) == 2
    assert "try again" in explain(e.value)


def test_failure_spend_limit_is_not_a_busy_minute(mock):
    mock.next = ["spend_limit"] * 3
    with pytest.raises(anthropic.RateLimitError) as e:
        ask(QUESTION)
    assert "our side" in explain(e.value)


def test_failure_reply_is_not_json(mock):
    mock.next = ["html"]
    with pytest.raises(anthropic.APIConnectionError):
        ask(QUESTION)


def test_failure_text_for_the_customer_hides_details(mock):
    mock.next = ["refusal"]
    with pytest.raises(Refused) as refused:
        ask(QUESTION)
    with pytest.raises(Truncated) as cut:
        ask(QUESTION, max_tokens=50)
    assert "cannot help" in explain(refused.value) and "cut off" in explain(cut.value)
    assert "req_" not in explain(refused.value) + explain(cut.value) + explain(KeyError("req_1"))


def test_failure_settings_of_the_client():
    assert first_call.client.timeout == 120 and first_call.client.max_retries == 2


def test_old_parameters_are_refused(mock):
    messages = [{"role": "user", "content": QUESTION}, {"role": "assistant", "content": "The answer is"}]
    with pytest.raises(anthropic.BadRequestError, match="prefill"):
        call_claude(messages)
