"""Step 3: a filter that may be ignored, and pages that may be empty."""
import httpx
import pytest

ASHA_ID, SEAN_ID = "a1" * 16, "b2" * 16


def test_open_incidents_behind_a_page_without_rows(open_cases, company):
    cases = open_cases("servicenow", ASHA_ID)
    assert [(case.id, case.title, case.status) for case in cases] == [
        ("INC0008980", "VPN down", "In Progress"), ("INC0008978", "Password expired", "On Hold")]
    assert len(company.requests) == 2  # and no third request, which could only be empty


@pytest.mark.parametrize("size", [1, 3, 7, 21, 100])
def test_the_page_size_does_not_change_the_result(open_cases, size):
    assert len(open_cases("servicenow", ASHA_ID, size=size)) == 2


def test_no_incident_at_all(open_cases):
    assert open_cases("servicenow", "d4" * 16) == []


@pytest.mark.parametrize("bad", ["", "a1", ASHA_ID + "^ORcaller_idISNOTEMPTY", "A1" * 16, "²" * 32, ASHA_ID + "\n",
                                 "javascript:gs.getUserID()"])
def test_a_bad_id_is_never_sent(open_cases, company, bad):
    from enterprise import VendorError
    with pytest.raises(VendorError) as e:
        open_cases("servicenow", bad)
    assert company.requests == [] and (not bad or bad not in str(e.value))


@pytest.mark.parametrize("field, other", [("caller_id", "caler_id"), ("active", "actve")])
def test_a_misspelt_filter_stops_the_adapter(with_vendors, field, other):
    """ServiceNow ignores the condition and sends the rows of everybody."""
    from enterprise import VendorError, servicenow

    async def go(vendors):
        vendor = vendors["servicenow"]
        ask = vendor.ask

        def misspelt(method, path, params):
            query = params["sysparm_query"].replace(f"{field}=", f"{other}=")
            return ask(method, path, params=params | {"sysparm_query": query})
        vendor.ask = misspelt
        return [case async for case in servicenow(vendor, ASHA_ID)]
    with pytest.raises(VendorError, match="does not match"):
        with_vendors(go)


def test_true_is_a_text(scripted):
    from enterprise import VendorError, servicenow

    async def read(vendor):
        return [case async for case in servicenow(vendor, ASHA_ID)]
    row = {"number": "INC1", "short_description": "x", "state": "1", "active": "false", "caller_id": ASHA_ID}
    with pytest.raises(VendorError):
        scripted([httpx.Response(200, json={"result": [row]}, headers={"X-Total-Count": "1"})], read)
    [case], _ = scripted([httpx.Response(200, json={"result": [row | {"active": "true", "state": "42"}]},
                                         headers={"X-Total-Count": "1"})], read)
    assert case.status == "state 42"  # an own state of this company


def test_without_the_total_we_do_not_guess(scripted):
    from enterprise import servicenow

    async def read(vendor):
        return [case async for case in servicenow(vendor, ASHA_ID)]
    with pytest.raises(KeyError):
        scripted([httpx.Response(200, json={"result": []})], read)
