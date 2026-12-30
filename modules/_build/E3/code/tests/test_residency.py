"""Steps 5 and 6: where the data may go, how long it may stay there, and what each shop costs."""
import json
from types import SimpleNamespace

import pytest

import spend
from first_call import call_claude_async, price
from tenants import TENANTS, Tenant

SONNET, OPUS, LOCAL = "claude-sonnet-5-6", "claude-opus-5-6", "ollama/gemma4:e2b"
HELLO = [{"role": "user", "content": "Hello"}]
BOTH = frozenset({"claude", "ollama"})


@pytest.fixture
def call(through):
    """One request of a shop with these rules. Gives the answer."""
    def run(**rules):
        shop = Tenant("test_shop", rules.pop("approved", BOTH), 5.0, **rules)
        return through(lambda gate: call_claude_async(gate.for_tenant(shop), HELLO))
    return run


# Step 5

@pytest.mark.parametrize("rules, model, reason", [
    ({}, OPUS, None), ({"zero_retention": True}, OPUS, "keeps data for 30 days"), ({"zero_retention": True}, SONNET, None),
    ({"zero_retention": True}, LOCAL, None), ({"approved": frozenset({"claude"})}, LOCAL, "not approved")])
def test_retention_decides_about_the_model(rules, model, reason):
    assert Tenant("x", rules.pop("approved", BOTH), 5.0, **rules).refuses(model) == reason


def test_retention_the_fallback_skips_the_model_that_keeps_data(call, mock, ollama):
    mock.down = {SONNET}
    assert call(zero_retention=True).model == LOCAL
    assert OPUS not in [body["model"] for body in mock.seen]


def test_retention_other_shops_still_get_that_model(call, mock):
    mock.down = {SONNET}
    assert call().model == OPUS


def test_geo_goes_with_every_request(call, mock):
    assert call(geo="us").usage.inference_geo == "us"
    assert mock.seen[-1]["inference_geo"] == "us"


def test_geo_is_not_sent_if_the_shop_has_no_wish(call, mock):
    call()
    assert "inference_geo" not in mock.seen[-1]


def test_geo_is_not_sent_to_our_own_machine(call, mock, ollama):
    mock.down = {SONNET, OPUS}
    assert call(geo="us").model == LOCAL and "inference_geo" not in json.dumps(ollama.seen)


def test_geo_the_wrong_place_is_an_error_in_the_log(through, caplog):
    from first_call import message
    shop = Tenant("test_shop", BOTH, 5.0, geo="us")

    async def ask(gate):
        msg = await call_claude_async(gate, HELLO)  # a shop without a wish, so it ran anywhere
        row = spend.reserve(gate.db, "test_shop", SONNET, 0.01, 5)
        gate.for_tenant(shop).settle(row, msg)
    through(ask)
    assert "gateway wrong place shop=test_shop wanted=us was=global" in caplog.text


def test_geo_us_costs_ten_percent_more():
    assert price(SONNET, 1_000_000, 0, geo="us") == pytest.approx(2.20)
    assert price(SONNET, 1_000_000, 0, geo="global") == price(SONNET, 1_000_000, 0) == 2.00


def test_geo_the_cost_and_the_reservation_know_it(call, through, monkeypatch):
    reserved, real = [], spend.reserve
    monkeypatch.setattr(spend, "reserve", lambda *a: reserved.append(a[3]) or real(*a))
    call()
    call(geo="us")
    assert reserved[1] == pytest.approx(reserved[0] * 1.1)
    spent = [row[0] for row in through.db.execute("SELECT dollars FROM spend ORDER BY id")]
    assert spent[1] == pytest.approx(spent[0] * 1.1)


def test_supplied_the_second_shop_wants_all_of_this():
    shop = TENANTS["second_shop"]
    assert (shop.geo, shop.zero_retention, shop.own_systems) == ("us", True, False)


# Step 6

@pytest.fixture
def spent(tmp_path):
    with spend.connect(str(tmp_path / "month.db")) as db:
        db.executemany("INSERT INTO spend (tenant, day, model, dollars, settled) VALUES (?, ?, ?, ?, 1)", [
            ("demo_shop", "2026-11-30", SONNET, 9.0), ("demo_shop", "2026-12-01", SONNET, 1.0), ("demo_shop", "2026-12-31", OPUS, 2.0),
            ("second_shop", "2026-12-15", SONNET, 0.5), ("second_shop", "2027-01-01", SONNET, 9.0)])
        yield db


@pytest.mark.parametrize("name, rows", [("2026-12", [("demo_shop", 2, 3.0), ("second_shop", 1, 0.5)]),
                                        ("2026-11", [("demo_shop", 1, 9.0)]), ("2025-12", [])])
def test_month_one_query_for_all_shops(spent, name, rows):
    assert [tuple(row) for row in spend.month(spent, name)] == rows
