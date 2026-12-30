"""The challenge: a fifth system. No file of the agent changes."""
import httpx
import pytest

from customer_ids import IDS
from enterprise import SYSTEMS

if "helpdesk" not in SYSTEMS:
    pytest.skip("the challenge is not solved yet", allow_module_level=True)

ASHA = "H-1001"


def test_all_pages(open_cases):
    assert [(c.system, c.id, c.title, c.status) for c in open_cases("helpdesk", ASHA)] == [
        ("helpdesk", "70", "Return label does not print", "first contact"),
        ("helpdesk", "68", "Driver did not ring", "with the carrier"),
        ("helpdesk", "66", "Parcel is wet", "waiting for a photo")]


def test_the_customers_are_known_there():
    assert (IDS["cust_001"]["helpdesk"], IDS["cust_002"]["helpdesk"]) == ("H-1001", "H-1002")


@pytest.mark.parametrize("bad", ["", "H-", "1001", "H-1001&state=done"])
def test_a_bad_id_is_never_sent(open_cases, company, bad):
    from enterprise import VendorError
    with pytest.raises(VendorError):
        open_cases("helpdesk", bad)
    assert company.requests == []


@pytest.mark.parametrize("wrong", [{"customer": "H-1002"}, {"state": "done"}])
def test_each_row_is_checked(scripted, wrong):
    from enterprise import VendorError

    async def read(vendor):
        return [case async for case in SYSTEMS["helpdesk"].cases(vendor, ASHA)]
    row = {"id": 1, "customer": ASHA, "state": "open", "headline": "x", "step": "y"}
    with pytest.raises(VendorError, match="does not match"):
        scripted([httpx.Response(200, json=[row | wrong])], read)


def test_the_agent_can_use_it(with_vendors, mock):
    from anthropic import AsyncAnthropic
    from case_tools import ask_cases

    async def go(vendors):
        async with AsyncAnthropic(max_retries=0) as client:
            return await ask_cases(client, vendors, "cust_001", "What is open at the helpdesk?")
    assert with_vendors(go).text.startswith("helpdesk: 70 (first contact)")
