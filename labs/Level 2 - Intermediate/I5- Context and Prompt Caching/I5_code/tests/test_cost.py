"""Step 2: ask for the cache, know its price, and see it in the log."""
import logging

import pytest
from anthropic.types import CacheCreation, Usage

from cost_report import report
from first_call import all_input, call_claude, cost, price, request

HELLO = [{"role": "user", "content": "Hello"}]
LONG = "The customer can return the item. " * 100
SONNET = "claude-sonnet-5-6"


@pytest.mark.parametrize("calls, dollars", [(1, 0.0085), (20, 0.0332), (200, 0.2672)])
def test_price_of_many_calls_with_a_cached_prefix(calls, dollars):
    first = price(SONNET, 500, 0, written=3000)
    assert first + (calls - 1) * price(SONNET, 500, 0, read=3000) == pytest.approx(dollars)


@pytest.mark.parametrize("model, read, written, one_hour", [
    (SONNET, 0.10, 2.50, 4.00), ("claude-opus-5-6", 0.20, 5.00, 8.00), ("claude-haiku-5-5", 0.05, 0.625, 1.00)])
def test_price_of_a_million_cached_tokens(model, read, written, one_hour):
    million = 1_000_000
    assert price(model, 0, 0, read=million) == pytest.approx(read)
    assert price(model, 0, 0, written=million) == pytest.approx(written)
    assert price(model, 0, 0, written_1h=million) == pytest.approx(one_hour)


def test_price_of_a_short_haiku_prompt():
    assert price("claude-haiku-5-5", 0, 0, read=100_000) == pytest.approx(0.001)
    assert price("claude-haiku-5-5", 1, 0, read=100_000) == pytest.approx(0.0050005)  # cached tokens make it long


def test_price_of_an_unknown_model():
    assert price("some-new-model", 10, 10, read=10) is None


def test_cost_reads_all_fields_of_the_usage():
    usage = Usage(input_tokens=100, output_tokens=10, cache_read_input_tokens=1000, cache_creation_input_tokens=500,
                  cache_creation=CacheCreation(ephemeral_5m_input_tokens=300, ephemeral_1h_input_tokens=200))
    # 100 + 1000 * 0.05 + 300 * 1.25 + 200 * 2 = 925 tokens at the full price
    assert cost(SONNET, usage) == pytest.approx((925 * 2 + 10 * 10) / 1_000_000)
    assert all_input(usage) == 1600


def test_cost_without_any_cache_field():
    usage = Usage(input_tokens=100, output_tokens=10)
    assert cost(SONNET, usage) == pytest.approx(0.0003) and all_input(usage) == 100


def test_request_without_cache_is_the_old_one():
    assert "cache_control" not in str(request(HELLO, system=LONG)) and request(HELLO, system=LONG)["system"] == LONG


def test_request_with_a_fixed_system_prompt():
    body = request(HELLO, system=LONG, cache="system")
    [block] = body["system"]
    assert block["text"] == LONG and block["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in body and body["messages"] == HELLO


def test_request_of_a_conversation_has_two_marks():
    body = request(HELLO, system=LONG, cache="conversation")
    assert body["cache_control"] == body["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_request_with_a_typing_error():
    with pytest.raises(ValueError):
        request(HELLO, cache="sytem")


def test_log_shows_the_whole_prompt_and_its_cached_part(mock, caplog):
    caplog.set_level(logging.INFO, logger="claude")
    call_claude(HELLO, system=LONG, cache="system")
    call_claude(HELLO, system=LONG, cache="system")
    one, two = [r.getMessage() for r in caplog.records if r.getMessage().startswith("claude request_id")]
    assert "in=852 cached=0 written=851 " in one and "in=852 cached=851 written=0 " in two
    assert "cost=$0.003230" in one and "cost=$0.001187" in two


def test_report_shows_the_share_of_the_cache():
    line = "claude request_id=a in={} cached={} written=0 out=1 thinking=0 cost=$0.01 seconds=1"
    assert "75% of the input read from the cache" in report("\n".join([line.format(100, 50), line.format(300, 250)]), 2)
    assert "cache" not in report("claude request_id=a in=5 out=1 cost=$0.01 seconds=1", 1)
