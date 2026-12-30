"""Challenge: pick_pages.py with ask_pdf(data, question) -> (page numbers, answer)."""
from io import BytesIO

import pytest
from pypdf import PdfWriter

pick_pages = pytest.importorskip("pick_pages", reason="the challenge is not started")


@pytest.fixture(scope="module")
def policy():
    from make_receipts import policy
    out = BytesIO()
    policy().write(out)
    return out.getvalue()


@pytest.mark.parametrize("question, page", [
    ("Can I get a refund for a damaged parcel?", 42), ("Is cash on delivery refunded in cash?", 118),
    ("What about digital goods after the first download?", 163)])
def test_challenge_finds_the_page(mock, policy, question, page):
    numbers, answer = pick_pages.ask_pdf(policy, question)
    assert page in numbers and len(numbers) <= 5 and f"Page {page}." in answer
    assert len(mock.seen) == 1


def test_challenge_words_on_every_page_do_not_win(mock, policy):
    numbers, _ = pick_pages.ask_pdf(policy, "General rules for sellers: is cash given back?")
    assert 118 in numbers


def test_challenge_sends_only_those_pages(mock, policy):
    import base64

    from pypdf import PdfReader
    numbers, _ = pick_pages.ask_pdf(policy, "Can I get a refund for a damaged parcel?")
    content = mock.seen[0]["messages"][0]["content"]
    sent = PdfReader(BytesIO(base64.b64decode(content[0]["source"]["data"])))
    assert [f"Page {n}." in page.extract_text() for n, page in zip(numbers, sent.pages, strict=True)] == [True] * len(numbers)
    assert all(str(n) in content[1]["text"] for n in numbers)


def test_challenge_no_match_costs_nothing(mock, policy):
    numbers, answer = pick_pages.ask_pdf(policy, "Quantum chromodynamics?")
    assert numbers == [] and answer and mock.seen == []


def test_challenge_a_scan_is_not_an_empty_answer(mock):
    writer, out = PdfWriter(), BytesIO()
    writer.add_blank_page(595, 842)
    writer.write(out)
    with pytest.raises(ValueError):
        pick_pages.ask_pdf(out.getvalue(), "refund?")
    assert mock.seen == []
