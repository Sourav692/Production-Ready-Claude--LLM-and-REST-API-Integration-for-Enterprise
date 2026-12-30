"""Step 3: the same status 500 can mean "never again" and "try again"."""
import httpx
import pytest
from fake_letters import fault, letter, stock

DETAIL = '<detail><w:UnknownSku xmlns:w="http://example.com/warehouse">SKU-1</w:UnknownSku></detail>'


@pytest.mark.parametrize("status", [500, 200])
def test_a_refusal_is_not_repeated(ask, status):
    from warehouse import SoapFault
    result, sent = ask(letter(fault("e:Client", DETAIL), status))
    assert isinstance(result, SoapFault) and result.reason == "UnknownSku" and len(sent) == 1


@pytest.mark.parametrize("code", ["e:Client", "Client", "e:Client.Authentication", "e:MustUnderstand", "x:Odd", ""])
def test_everything_but_server_is_final(ask, code):
    from warehouse import SoapFault
    result, sent = ask(letter(fault(code, "<detail/>"), 500))
    assert isinstance(result, SoapFault) and result.reason != "UnknownSku" and len(sent) == 1


@pytest.mark.parametrize("trouble", [letter(fault("e:Server"), 500), letter(fault("e:Server.Busy"), 500),
                                     httpx.Response(502, text="<h1>Bad gateway</h1>"), httpx.ReadTimeout, httpx.ConnectError])
def test_trouble_over_there_is_repeated(ask, trouble):
    result, sent = ask(trouble, trouble, letter(stock()))
    assert result == 7 and len(sent) == 3


def test_three_attempts_and_then_a_short_error(ask):
    from enterprise import VendorError
    from warehouse import SoapFault
    result, sent = ask(*[letter(fault("e:Server"), 500)] * 9)
    assert isinstance(result, VendorError) and not isinstance(result, SoapFault) and len(sent) == 3
    assert str(result) == "warehouse: status 500"


def test_the_text_of_a_fault_stays_out_of_our_message(ask):
    assert "db-7" not in str(ask(letter(fault("e:Client"), 500))[0])


def test_a_login_problem_is_final(ask):
    result, sent = ask(httpx.Response(401))
    assert str(result) == "warehouse: status 401" and len(sent) == 1


def test_an_operation_that_changes_something_is_not_repeated():
    """reading=False, for a reservation. After a timeout, nobody knows whether it was done."""
    import asyncio

    from warehouse import Warehouse
    sent = []

    def answer(request):
        sent.append(request)
        raise httpx.ReadTimeout("planned")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://warehouse") as http:
            await Warehouse(http).call("ReserveStock", reading=False, Sku="SKU-1")
    with pytest.raises(httpx.ReadTimeout):
        asyncio.run(go())
    assert len(sent) == 1
