"""Step 2: one question to the warehouse, written and read as XML."""
import asyncio

import httpx
import pytest
from fake_letters import NS, SOAP, letter, stock


def test_the_mock_knows_two_products(company):
    from warehouse import connect

    async def go():
        async with connect() as warehouse:
            return [await warehouse.stock(sku) for sku in ("SKU-1", "SKU-2")]
    assert asyncio.run(go()) == [7, 0]


def test_the_question_is_a_soap_letter(ask):
    from defusedxml import ElementTree
    result, [request] = ask(letter(stock()))
    assert result == 7 and request.method == "POST" and request.url.path == "/soap/warehouse"
    assert request.headers["soapaction"] == f'"{NS}/GetStock"' and request.headers["content-type"].startswith("text/xml")
    assert ElementTree.fromstring(request.content).findtext(f"{{{SOAP}}}Body/{{{NS}}}GetStock/{{{NS}}}Sku") == "SKU-1"


def test_values_cannot_become_tags():
    from defusedxml import ElementTree
    from warehouse import envelope
    evil = "1</Sku><Admin>yes</Admin><Sku> & আশা"
    [body] = ElementTree.fromstring(envelope("GetStock", Sku=evil))
    assert [(child.tag, child.text) for child in body[0]] == [(f"{{{NS}}}Sku", evil)]


@pytest.mark.parametrize("sku", ["", "SKU-", "SKU-1 ", "SKU-1\n", "sku-1", "SKU-1234567", "SKU-১"])
def test_a_wrong_sku_is_never_sent(ask, sku):
    result, sent = ask(sku=sku)
    assert isinstance(result, ValueError) and sent == []


@pytest.mark.parametrize("answer", [
    letter(stock(quantity="")), letter(stock(quantity="-1")), letter(stock(quantity="many")), letter(stock(sku="SKU-2")),
    letter(stock(name="OtherResponse")), letter(stock(ns="http://example.com/other")), letter(""),
    httpx.Response(200, text="<html><p>Please log in</html>"), httpx.Response(200, text=""),
    httpx.Response(200, content=b'<?xml version="1.0" encoding="nonsense"?><a/>')])
def test_an_unusable_answer_is_an_error_and_never_a_number(ask, answer):
    from enterprise import VendorError
    result, sent = ask(answer)
    assert isinstance(result, VendorError) and len(sent) == 1


def test_a_letter_with_a_dtd_is_refused(ask):
    """Entities are the tool of XML attacks. SOAP does not allow the DTD that they need."""
    from enterprise import VendorError
    dtd = '<!DOCTYPE x [<!ENTITY seven "7">]>'
    assert isinstance(ask(letter(stock(quantity="&seven;"), before=dtd))[0], VendorError)
    assert isinstance(ask(letter(stock(), before="<!DOCTYPE x>"))[0], VendorError)


def test_a_missing_setting_stops_the_program_at_the_start(monkeypatch):
    from warehouse import connect

    async def go():
        async with connect():
            pass
    monkeypatch.delenv("ENTERPRISE_URL", raising=False)
    monkeypatch.delenv("WAREHOUSE_URL", raising=False)
    with pytest.raises(KeyError, match="WAREHOUSE_URL"):
        asyncio.run(go())
