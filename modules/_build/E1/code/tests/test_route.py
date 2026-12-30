"""Step 3: who is asked, in which order, and who is told."""
import logging

import anthropic
import pytest

from first_call import call_claude_async, stream_claude
from gateway import Unavailable

SONNET, OPUS, LOCAL = "claude-sonnet-5-6", "claude-opus-5-6", "ollama/gemma4:e2b"
ASK = [{"role": "user", "content": "Was ord_0001 charged twice?"}]
RESULT = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "{}"}]}


async def ask(gate, **options):
    return await call_claude_async(gate, ASK, prompt="test", **options)


def asked(mock) -> list[str]:
    return [body["model"] for body in mock.seen]


def test_a_good_day_uses_the_first_model_only(through, mock, spans, caplog):
    assert through(ask).model == SONNET
    assert asked(mock) == [SONNET] and "fallback" not in caplog.text
    assert "resolvedesk.fallback" not in spans("ask test")[0].attributes


def test_an_overloaded_model_is_replaced_and_everybody_can_see_it(through, mock, spans, caplog):
    mock.down = {SONNET}
    assert through(ask).model == OPUS
    assert asked(mock) == [SONNET, OPUS]
    assert f"fallback to={OPUS}" in caplog.text and "529" in caplog.text
    assert spans("ask test")[0].attributes["resolvedesk.fallback"] == f"{SONNET}: 529"


@pytest.mark.parametrize("event, kind", [("400", anthropic.BadRequestError), ("401", anthropic.AuthenticationError),
                                         ("spend_limit", anthropic.EnforcedSpendLimitReachedError)])
def test_our_own_mistake_goes_to_nobody_else(through, mock, ollama, event, kind):
    mock.next = [event]
    with pytest.raises(kind):
        through(ask)
    assert asked(mock) == [SONNET] and ollama.seen == []


def test_a_rate_limit_moves_one_request_and_opens_no_breaker(through, mock):
    async def work(gate):
        for _ in range(8):
            mock.next = ["429"]
            assert (await ask(gate)).model == OPUS
        return (await ask(gate)).model
    assert through(work) == SONNET


def test_a_web_page_instead_of_json_is_a_failure_too(through, mock):
    mock.next = ["html"]
    assert through(ask).model == OPUS


def test_the_breaker_spares_a_sick_model_and_finds_out_when_it_is_well(through, mock):
    mock.down = {SONNET}

    async def work(gate):
        for _ in range(8):
            await ask(gate)
        assert asked(mock).count(SONNET) == 5
        through.clock.now += 30
        await ask(gate)
        await ask(gate)
        assert asked(mock).count(SONNET) == 6  # one test, and it failed
        mock.down = set()
        through.clock.now += 30
        return [(await ask(gate)).model for _ in range(2)]
    assert through(work) == [SONNET, SONNET]


def test_a_broken_fallback_does_not_hide_the_real_reason(through, mock):
    for second in ("400", "429"):  # 400, for example: the second model needs a setting that we do not have
        mock.next = ["529", second]
        with pytest.raises(anthropic.InternalServerError):
            through(ask, approved=("claude",))


def test_a_company_that_is_not_approved_gets_nothing(through, mock, ollama, caplog):
    mock.down = {SONNET, OPUS}
    with pytest.raises(anthropic.InternalServerError):
        through(ask, approved=("claude",))
    assert ollama.seen == [] and f"{LOCAL}: not approved" in caplog.text


def test_all_breakers_open_is_an_answer_of_its_own(through, mock):
    mock.down = {SONNET, OPUS}

    async def work(gate):
        for _ in range(5):
            with pytest.raises(anthropic.InternalServerError):
                await ask(gate)
        with pytest.raises(Unavailable):
            await ask(gate)
    through(work, approved=("claude",))
    assert len(mock.seen) == 10


def test_a_tool_loop_stays_with_its_model(through, mock):
    loop = [*ASK, {"role": "assistant", "content": [
        {"type": "tool_use", "id": "toolu_1", "name": "get_order", "input": {}}]}, RESULT]
    mock.down = {OPUS}
    with pytest.raises(anthropic.InternalServerError):
        through(lambda gate: call_claude_async(gate, loop, model=OPUS))
    assert asked(mock) == [OPUS]


def test_the_caller_may_name_the_first_model(through, mock):
    mock.down = {OPUS}
    assert through(lambda gate: ask(gate, model=OPUS)).model == SONNET
    assert asked(mock) == [OPUS, SONNET]


def test_a_model_without_a_price_stops_the_start(through):
    with pytest.raises(ValueError, match="no price"):
        through(ask, route=("claude-typo",))


async def read(gate):
    async with stream_claude(gate, ASK, prompt="test") as stream:
        words = [text async for text in stream.text_stream]
        return "".join(words), (await stream.get_final_message()).model


def test_a_stream_falls_back_before_its_first_word(through, mock):
    mock.down = {SONNET}
    text, model = through(read)
    assert model == OPUS and "payment provider" in text


def test_a_stream_that_breaks_later_is_not_started_again(through, mock):
    mock.next = ["error_midway"]
    with pytest.raises(anthropic.APIError):
        through(read)
    assert asked(mock) == [SONNET]


def test_a_refusal_is_an_answer_and_not_a_failure(through, mock):
    from first_call import Refused
    mock.next = ["refusal"]
    with pytest.raises(Refused):
        through(ask)
    assert asked(mock) == [SONNET]


def test_a_model_that_hangs_is_given_up(through, mock, monkeypatch):
    import gateway
    monkeypatch.setattr(gateway, "MODEL_SECONDS", 0.3)
    mock.next = ["slow"]
    assert through(ask).model == OPUS


def test_a_model_outside_the_route_is_refused(through, mock):
    with pytest.raises(ValueError, match="not in the route"):
        through(lambda gate: ask(gate, model="claude-haiku-5-5"))
    assert mock.seen == []
