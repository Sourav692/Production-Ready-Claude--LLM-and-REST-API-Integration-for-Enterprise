"""Step 4: two more query languages, and two more ways to turn the page."""
import httpx
import pytest

JIRA_ID = "712020:asha-01"


def test_jira_reads_all_pages(open_cases):
    assert [(c.id, c.title, c.status) for c in open_cases("jira", JIRA_ID)] == [
        ("SUP-40", "Login fails", "To Do"), ("SUP-38", "Cart is empty after payment", "In Review"),
        ("SUP-36", "Dark mode is too dark", "Parked")]


@pytest.mark.parametrize("bad", ["", 'x" OR project = "HR', "a b", JIRA_ID + "\n"])
def test_jira_never_sends_a_bad_id(open_cases, company, bad):
    from enterprise import VendorError
    with pytest.raises(VendorError):
        open_cases("jira", bad)
    assert company.requests == []


def issue(who=JIRA_ID, category="new"):
    return {"key": "SUP-1", "fields": {"summary": "x", "reporter": {"accountId": who},
                                       "status": {"name": "Done", "statusCategory": {"key": category}}}}


@pytest.mark.parametrize("wrong", [issue(who="712020:boss"), issue(category="done")])
def test_jira_checks_each_row(scripted, wrong):
    from enterprise import VendorError, jira

    async def read(vendor):
        return [case async for case in jira(vendor, JIRA_ID)]
    with pytest.raises(VendorError, match="does not match"):
        scripted([httpx.Response(200, json={"issues": [issue(), wrong]})], read)
    [case], _ = scripted([httpx.Response(200, json={"issues": [issue()]})], read)
    assert case.status == "Done"  # only a name. The category says that it is open


def test_jira_waits_and_asks_again_after_a_429(open_cases, company):
    company.jira_429 = 1
    assert len(open_cases("jira", JIRA_ID)) == 3


def test_jira_the_reason_of_a_limit_is_reported(open_cases, company):
    from enterprise import VendorError
    company.jira_429 = 9
    with pytest.raises(VendorError, match="jira: status 429 jira-burst-based"):
        open_cases("jira", JIRA_ID)


def test_sap_reads_all_pages_from_its_own_host(open_cases):
    """The link to the next page has a host name that only works inside the company of the customer."""
    assert [(c.id, c.title, c.status) for c in open_cases("sap", "10100001")] == [
        ("1000", "Order PO-77", "Not started"), ("998", "Order PO-76", "In progress"), ("996", "Order PO-74", "In progress")]


@pytest.mark.parametrize("bad", ["", "10100001' or SoldToParty ne '", "12345678901", "١٢٣"])
def test_sap_never_sends_a_bad_id(open_cases, company, bad):
    from enterprise import VendorError
    with pytest.raises(VendorError):
        open_cases("sap", bad)
    assert company.requests == []


@pytest.mark.parametrize("wrong", [{"SoldToParty": "10100002"}, {"OverallSDProcessStatus": "C"}])
def test_sap_checks_each_row(scripted, wrong):
    from enterprise import VendorError, sap

    async def read(vendor):
        return [case async for case in sap(vendor, "10100001")]
    row = {"SalesOrder": "1", "PurchaseOrderByCustomer": "PO", "SoldToParty": "10100001", "OverallSDProcessStatus": "A"}
    with pytest.raises(VendorError, match="does not match"):
        scripted([httpx.Response(200, json={"d": {"results": [row | wrong]}})], read)
