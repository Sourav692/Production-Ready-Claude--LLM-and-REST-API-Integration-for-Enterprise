"""Step 6: a write with a token, its cookie, and a reference that keeps it from happening twice."""
import pytest

SAP_ID = "10100001"


@pytest.fixture
def order(with_vendors):
    from enterprise import sap_order_once
    return lambda reference, customer=SAP_ID: with_vendors(lambda v: sap_order_once(v["sap"], customer, reference))


def created(company):
    return [r for r in company.requests if r.startswith("POST")]


def test_the_same_reference_gives_the_same_order(order, company):
    assert order("RD-1") == ("1001", True)
    assert order("RD-1") == ("1001", False)
    assert len(created(company)) == 1
    assert order("RD-2") == ("1002", True)


def test_the_reference_belongs_to_one_customer(order):
    assert order("RD-1") == ("1001", True)
    assert order("RD-1", "10100002") == ("1002", True)


def test_a_lost_answer_is_not_repeated_blindly(order, company):
    from enterprise import VendorError
    company.lost = 1
    with pytest.raises(VendorError, match="504"):
        order("RD-1")
    assert len(created(company)) == 1  # it may have worked, so nobody sends it again
    assert order("RD-1") == ("1001", False)  # the second run looks first, and finds it


def test_the_token_works_only_with_its_cookie(with_vendors):
    from enterprise import VendorError, sap_order_once

    async def go(vendors):
        vendor = vendors["sap"]
        ask = vendor.ask

        def forgetful(method, path, **kw):
            if method == "POST":
                vendor.http.cookies.clear()
            return ask(method, path, **kw)
        vendor.ask = forgetful
        await sap_order_once(vendor, SAP_ID, "RD-1")
    with pytest.raises(VendorError, match="sap: status 403"):
        with_vendors(go)


@pytest.mark.parametrize("bad", ["", "RD-1' or '1' eq '1", "rd 1", "X" * 36])
def test_a_bad_reference_is_never_sent(order, company, bad):
    from enterprise import VendorError
    with pytest.raises(VendorError):
        order(bad)
    assert company.requests == []


def test_the_reading_adapter_shows_the_new_order(order, open_cases):
    order("RD-1")
    assert open_cases("sap", SAP_ID)[0].title == "Order RD-1"
