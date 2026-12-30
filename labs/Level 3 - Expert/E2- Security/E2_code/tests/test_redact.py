"""Step 4: placeholders for personal data."""
import pytest

import measure_pii
from redact import Redactor, without_links

CARD = "4111 1111 1111 1111"


@pytest.mark.parametrize("text, shown", [
    ("Mail asha@example.com.", "Mail [EMAIL_1]."),
    ("Call +91 98765 43210 now", "Call [PHONE_1] now"),
    ("Call 98765-43210", "Call [PHONE_1]"),
    (f"Card {CARD}.", "Card [CARD_1]."),
    ("ord_0001, INR 1,840.00 on 2026-12-01", "ord_0001, INR 1,840.00 on 2026-12-01"),
    ("Invoice 1234567890123456", "Invoice 1234567890123456"),
    ("Invoice 1234567890123456 26", "Invoice 1234567890123456 26")])
def test_supplied_simple_cases(text, shown):
    assert Redactor().redact(text) == shown


@pytest.mark.parametrize("text", [f"{CARD} 12/28", f"{CARD} 2026", f"Order 7 {CARD}", f"500 {CARD} 123"])
def test_card_with_other_numbers_beside_it(text):
    shown = Redactor().redact(text)
    assert "4111" not in shown and shown == text.replace(CARD, "[CARD_1]")


def test_card_hides_the_longest_run_that_fits():
    assert Redactor().redact(f"0 {CARD}") == "[CARD_1]"  # the check sum fits with the 0 too. Rather too much than too little


@pytest.mark.parametrize("text", ["(98765) 43210", "987 654 3210", "0 98765 43210", "९८७६५४३२१०", "987\u200b6543210"])
def test_phone_in_other_shapes(text):
    assert Redactor().redact(text) == "[PHONE_1]"


def test_text_in_hindi_keeps_its_joiners():
    text = "क्\u200dष और क्\u200cष"  # these two characters change how the letters look
    assert Redactor().redact(text) == text


def test_token_one_person_is_one_placeholder():
    mask = Redactor()
    assert mask.redact("98765 43210, +919876543210, Asha@Example.com, asha@example.com, b@example.com") == \
        "[PHONE_1], [PHONE_1], [EMAIL_1], [EMAIL_1], [EMAIL_2]"
    assert mask.redact("Again b@example.com") == "Again [EMAIL_2]"


def test_token_a_key_is_hidden():
    key = "sk-ant-" + "api03-" + "x" * 30
    mask = Redactor()
    assert mask.restore(mask.redact(f"my key {key}", readers_own=True)) == "my key [KEY_1]"


def test_restore_for_the_writer():
    mask = Redactor()
    assert mask.redact(f"I am asha@example.com, {CARD}", readers_own=True) == "I am [EMAIL_1], [CARD_1]"
    assert mask.restore("We write to [EMAIL_1] about [CARD_1].") == "We write to asha@example.com about [CARD_1]."


def test_restore_nothing_that_came_from_a_tool():
    mask = Redactor()
    mask.redact("I am asha@example.com and I want [EMAIL_2]", readers_own=True)
    mask.redact("Internal: meera@example.org")
    assert mask.restore("[EMAIL_1] [EMAIL_2] [EMAIL_10]") == "asha@example.com [EMAIL_2] [EMAIL_10]"


def test_data_goes_into_lists_and_leaves_numbers():
    found = Redactor().data({"cases": [{"title": "from a@example.com", "n": 9876543210}], "more": False, "x": None})
    assert found == {"cases": [{"title": "from [EMAIL_1]", "n": 9876543210}], "more": False, "x": None}


def test_measured_hits_and_misses():
    total, hidden, missed, harmed = measure_pii.measure()
    assert (total, hidden, harmed) == (29, 20, [])
    assert any("Asha Rao" in text for text in missed)  # no pattern knows a name


# --- step 5: links
@pytest.mark.parametrize("text", [
    "https://collect.example/i.png?data=1", "HTTP://collect.example", "//collect.example/x", "www.collect.example/login",
    "https://my-shop.example/x", "https://shop.example.collect.example/x", "https://shop.example@collect.example/x"])
def test_links_foreign_ones_go(text):
    shown = without_links(f"See {text} now")
    assert shown == "See [link removed] now"


def test_links_ours_stay():
    text = "See https://shop.example/orders/1 and ![x](https://collect.example/i.png)."
    assert without_links(text) == "See https://shop.example/orders/1 and ![x]([link removed])."
