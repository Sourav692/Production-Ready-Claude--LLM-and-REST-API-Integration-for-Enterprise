"""Step 2: a safe query, every page, and only the rows that we asked for."""
import httpx
import pytest

ASHA, SEAN = "asha@example.com", "sean.o'brien@example.com"


def test_all_open_cases_in_one_shape(open_cases):
    from enterprise import Case
    assert open_cases("salesforce", ASHA) == [
        Case("salesforce", "500A000", "Charged twice for ord_0001", "New"),
        Case("salesforce", "500A002", "Late parcel", "Escalated"),
        Case("salesforce", "500A004", "", "Waiting for parts")]  # without a subject


@pytest.mark.parametrize("text, safe", [("asha", "'asha'"), ("o'brien", r"'o\'brien'"), ("a\\", r"'a\\'"),
                                        ("a\\' OR Id != '", r"'a\\\' OR Id != \''")])
def test_soql_text_stays_a_text(text, safe):
    from enterprise import soql
    assert soql(text) == safe


def test_a_name_with_a_quote_works(open_cases):
    assert len(open_cases("salesforce", SEAN)) == 12


def test_the_attack_finds_nothing(open_cases):
    assert open_cases("salesforce", "x' OR ContactEmail LIKE '%") == []


def test_another_way_of_writing_the_address_is_fine(open_cases):
    assert len(open_cases("salesforce", "Asha@Example.com")) == 3


def row(**new):
    return {"Id": "500", "Subject": "Late", "Status": "New", "IsClosed": False, "ContactEmail": ASHA} | new


def read(vendor):
    async def go():
        from enterprise import salesforce
        return [case async for case in salesforce(vendor, ASHA)]
    return go()


@pytest.mark.parametrize("wrong", [{"ContactEmail": "boss@example.com"}, {"IsClosed": True}])
def test_a_row_that_does_not_fit_stops_everything(scripted, wrong):
    from enterprise import VendorError
    page = httpx.Response(200, json={"done": True, "records": [row(**wrong)]})
    with pytest.raises(VendorError, match="does not match"):
        scripted([page], read)


def test_the_login_never_goes_to_another_host(scripted):
    pages = [httpx.Response(200, json={"done": False, "nextRecordsUrl": "https://evil.example/query/2?a=1", "records": [row()]}),
             httpx.Response(200, json={"done": True, "records": [row(Id="501")]})]
    cases, sent = scripted(pages, read)
    assert [case.id for case in cases] == ["500", "501"]
    assert str(sent[1].url) == "http://vendor/query/2?a=1"


def test_errors_do_not_show_the_customer(scripted, caplog):
    from enterprise import VendorError
    refused = httpx.Response(400, json=[{"errorCode": "MALFORMED_QUERY", "message": f"near {ASHA}"}])
    with pytest.raises(VendorError) as e:
        scripted([refused], read)
    assert str(e.value) == "salesforce: status 400 MALFORMED_QUERY"
    assert "asha" not in caplog.text


def test_a_new_token_after_a_401(with_vendors):
    """Salesforce does not say how long a token is valid. When it refuses one, we get another."""
    import mock_enterprise
    from enterprise import salesforce

    async def go(vendors):
        assert len([case async for case in salesforce(vendors["salesforce"], ASHA)]) == 3
        mock_enterprise.SF_TOKENS.clear()  # an administrator ends the session
        return [case async for case in salesforce(vendors["salesforce"], ASHA)]
    assert len(with_vendors(go)) == 3


def test_spans_name_the_system_and_no_customer(open_cases, spans):
    open_cases("salesforce", ASHA)
    found = spans("GET salesforce")
    assert len(found) == 2
    assert "asha" not in str([dict(s.attributes) for s in found])
