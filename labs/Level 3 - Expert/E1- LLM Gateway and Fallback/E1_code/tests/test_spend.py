"""Step 4: the money is reserved before the call."""
import subprocess
import sys

import anthropic
import pytest

import spend
from first_call import call_claude_async, cost, price, stream_claude
from gateway import most
from spend import OverBudget, reserve, settle

SONNET, OPUS = "claude-sonnet-5-6", "claude-opus-5-6"
ASK = [{"role": "user", "content": "Was ord_0001 charged twice?"}]


@pytest.fixture
def db(tmp_path):
    with spend.connect(str(tmp_path / "s.db")) as db:
        yield db


def rows(db) -> list[tuple]:
    return db.execute("SELECT model, dollars, settled FROM spend ORDER BY id").fetchall()


async def ask(gate, **options):
    return await call_claude_async(gate, ASK, **options)


def test_reserve_up_to_the_limit_and_not_more(db):
    reserve(db, "a", SONNET, 0.6, limit=1.0)
    reserve(db, "a", SONNET, 0.4, limit=1.0)
    with pytest.raises(OverBudget):
        reserve(db, "a", SONNET, 0.01, limit=1.0)
    assert len(rows(db)) == 2


def test_reserve_tenants_and_days_do_not_share(db, monkeypatch):
    reserve(db, "a", SONNET, 1.0, limit=1.0)
    reserve(db, "b", SONNET, 1.0, limit=1.0)
    monkeypatch.setattr(spend, "today", lambda: "2099-01-01")
    reserve(db, "a", SONNET, 1.0, limit=1.0)


def test_settle_gives_the_rest_back(db):
    row = reserve(db, "a", SONNET, 0.4, limit=1.0)
    reserve(db, "a", SONNET, 0.5, limit=1.0)
    settle(db, row, 0.1)
    assert rows(db) == [(SONNET, 0.1, 1), (SONNET, 0.5, 0)]
    reserve(db, "a", SONNET, 0.4, limit=1.0)


def test_reserve_two_programs_cannot_both_take_the_last_dollar(tmp_path):
    code = ("import spend, sys\nwith spend.connect(sys.argv[1]) as db:\n  for _ in range(20):\n    try: spend.reserve(db, 'a', 'm', 0.1, 1.05)\n"
            "    except spend.OverBudget: pass")
    path = str(tmp_path / "s.db")
    with spend.connect(path):
        pass
    programs = [subprocess.Popen([sys.executable, "-c", code, path], cwd=spend.__file__.rpartition("/")[0] or ".") for _ in range(4)]
    assert [program.wait(20) for program in programs] == [0] * 4
    with spend.connect(path) as db:
        assert len(rows(db)) == 10


def test_most_is_more_than_the_real_cost(through):
    body = {"system": "s" * 3000, "messages": [{"role": "user", "content": "नमस्ते " * 300}], "max_tokens": 4096}
    msg = through(ask)
    assert most(SONNET, body) > price(SONNET, 0, 4096) + price(SONNET, 1000 + 1800, 0)
    assert most(SONNET, {"system": "s", "messages": ASK, "max_tokens": 4096}) > cost(SONNET, msg.usage)
    assert most(SONNET, body | {"tools": [{"description": "t" * 3000}]}) > most(SONNET, body)
    assert most(OPUS, body) == pytest.approx(2 * most(SONNET, body))


def test_most_does_not_count_the_letters_of_a_picture():
    picture = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "A" * 6_000_000}}
    body = {"system": "s", "messages": [{"role": "user", "content": [picture]}], "max_tokens": 1000}
    assert price(SONNET, 4784, 1000) < most(SONNET, body) < 0.10


def test_a_call_is_settled_with_its_real_cost(through):
    msg = through(ask)
    assert rows(through.db) == [(SONNET, pytest.approx(cost(SONNET, msg.usage)), 1)]


def test_the_fallback_has_its_own_price(through, mock):
    mock.down = {SONNET}
    msg = through(ask)
    assert rows(through.db) == [(SONNET, 0, 1), (OPUS, pytest.approx(cost(OPUS, msg.usage)), 1)]


def test_without_money_nothing_is_sent(through, mock, ollama, caplog):
    with pytest.raises(OverBudget):
        through(ask, dollars=0.01)
    assert mock.seen == [] and ollama.seen == [] and "gateway limit test_shop" in caplog.text


def test_too_little_money_for_the_dearer_fallback_is_still_a_temporary_failure(through, mock):
    mock.down = {SONNET}
    with pytest.raises(anthropic.InternalServerError):
        through(ask, approved=("claude",), dollars=0.06)


def test_after_a_timeout_the_money_stays_reserved(through, mock, monkeypatch):
    import gateway
    monkeypatch.setattr(gateway, "MODEL_SECONDS", 0.3)
    mock.next = ["slow"]
    through(ask)
    (model, dollars, settled), _ = rows(through.db)
    assert model == SONNET and dollars > 0.04 and not settled


def test_a_call_that_never_arrived_costs_nothing(through):
    with pytest.raises(anthropic.APIConnectionError):
        through(ask, approved=("claude",), address="http://127.0.0.1:9")
    assert rows(through.db) == [(SONNET, 0, 1), (OPUS, 0, 1)]


def test_a_stream_is_settled_at_its_end(through):
    async def read(gate):
        async with stream_claude(gate, ASK) as stream:
            assert rows(gate.db)[0][2] == 0
            return await stream.get_final_message()
    msg = through(read)
    assert rows(through.db) == [(SONNET, pytest.approx(cost(SONNET, msg.usage)), 1)]


def test_a_stream_without_an_end_stays_reserved(through, mock):
    async def leave(gate):
        async with stream_claude(gate, ASK) as stream:
            async for _ in stream.text_stream:
                break
    through(leave)
    assert rows(through.db)[0][2] == 0
