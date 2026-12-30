"""Step 2: percentiles, error rate and cost from traces."""
import pytest

import measure
import show_trace


def span(name, start, end, trace="t1", **facts):
    return show_trace.Span(**{**{field: None for field in show_trace.Span.__dataclass_fields__},
                              "trace": trace, "name": name, "start": start, "end": end, "facts": facts})


def call(start, end, cost, tokens, cached, output):
    ours = span("ask triage", start, end, **{"gen_ai.prompt.version": "v1", "resolvedesk.cost_usd": cost})
    sdk = span("anthropic.messages.create", start, end, **{
        "gen_ai.usage.input_tokens": tokens, "gen_ai.usage.cache_read.input_tokens": cached, "gen_ai.usage.output_tokens": output})
    return [ours, sdk]


@pytest.mark.parametrize("share, expected", [(0.5, 50), (0.95, 95), (0.99, 99)])
def test_percentile_of_1_to_100(share, expected):
    assert measure.percentile([*range(100, 0, -1)], share) == expected


def test_one_slow_ticket_in_ten_shows_in_p95_and_not_in_p50():
    seconds = [2.0] * 9 + [60.0]
    assert (measure.percentile(seconds, 0.5), measure.percentile(seconds, 0.95)) == (2.0, 60.0)


@pytest.mark.parametrize("count, share, expected", [(100, 0.99, True), (99, 0.99, False), (20, 0.95, True), (19, 0.95, False), (4, 0.5, True)])
def test_a_percentile_needs_enough_values(count, share, expected):
    assert measure.enough(count, share) is expected


def test_line_says_when_there_are_too_few_values():
    assert "p99 too few" in measure.line("time", [1.0] * 20) and "1.00 s" in measure.line("time", [1.0] * 20)


def ticket(**change):
    spans = [span("POST /v1/webhooks/tickets", 0, 0.1), *call(5, 7, 0.002, 400, 0, 100),
             span("process ticket", 5, 6, **{"resolvedesk.status": "queued"}),
             span("process ticket", 60, 65, **{"resolvedesk.status": change.get("status", "done")}),
             *call(61, 64, 0.001, 1000, 900, 50)]
    return measure.ticket_of(spans)


def test_time_runs_from_the_webhook_to_the_last_attempt():
    assert ticket().seconds == 65


def test_the_last_attempt_decides():
    assert ticket().status == "done" and ticket(status="dead").status == "dead"


def test_cost_of_all_attempts_counts():
    assert ticket().dollars == pytest.approx(0.003) and ticket().calls == 2


def test_cached_tokens_do_not_count_for_the_limit():
    assert ticket().uncached == 500 and ticket().output == 150


def test_time_in_claude():
    assert ticket().claude_seconds == 5


def test_a_trace_without_a_ticket():
    assert measure.ticket_of([span("POST /v1/ask", 0, 1)]) is None


def one(status, seconds=1.0, dollars=0.01):
    return measure.Ticket(seconds, status, dollars, 2, 800, 200, 4.0)


def test_error_rate_leaves_out_what_is_not_finished():
    assert "3 ended, 1 not yet, 1 dead: error rate 33.3%" in measure.report([one("done"), one("done"), one("dead"), one("queued")])[0]


def test_dead_tickets_make_the_solved_ones_more_expensive():
    text = "\n".join(measure.report([one("done"), one("dead")]))
    assert "$0.0200 for each solved ticket" in text


def test_numbers_for_capacity_are_about_one_call():
    assert "2.0 calls for each ticket. One call: 2.0 s, 400 uncached input tokens, 100 output tokens" in measure.report([one("done")])[-1]


@pytest.mark.parametrize("tickets", [[], [one("queued")]])
def test_nothing_finished(tickets):
    assert measure.report(tickets) == ["no finished tickets"]


def test_all_dead():
    assert "nothing solved" in "\n".join(measure.report([one("dead")]))
