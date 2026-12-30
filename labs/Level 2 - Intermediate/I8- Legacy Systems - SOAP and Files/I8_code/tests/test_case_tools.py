"""Step 5: one tool for Claude, for one customer, with short results."""
import json

import pytest
from fake_claude import FakeClaude, says, wants


def results(fake):
    return [json.loads(r["content"]) if not r["is_error"] else r["content"] for r in fake.requests[1]["messages"][-1]["content"]]


@pytest.fixture
def ask(with_vendors):
    """Claude asks for these systems in one turn. Gives what the tool sent back, and the fake."""
    def run(customer_id, *names, **more):
        from case_tools import ask_cases
        fake = FakeClaude(wants(*[("find_cases", {"system": name, **more}) for name in names]), says("Done."))
        with_vendors(lambda vendors: ask_cases(fake, vendors, customer_id, "What is open?"))
        return results(fake), fake
    return run


def test_four_systems_one_shape(ask):
    found, _ = ask("cust_001", "salesforce", "servicenow", "jira", "sap")
    assert [len(r["cases"]) for r in found] == [3, 2, 3, 3]
    assert {tuple(case) for r in found for case in r["cases"]} == {("id", "title", "status")}
    assert not any(r["more_exist"] for r in found)


def test_claude_can_choose_only_the_system(ask):
    from enterprise import SYSTEMS
    _, fake = ask("cust_001", "jira")
    [tool] = fake.requests[0]["tools"]
    assert list(tool["input_schema"]["properties"]) == ["system"]
    assert tool["input_schema"]["properties"]["system"]["enum"] == list(SYSTEMS)
    sent = str(fake.requests)
    assert not any(secret in sent for secret in ("cust_001", "asha@example.com", "712020:asha-01", "a1a1", "10100001"))


def test_another_customer_in_the_input_changes_nothing(ask):
    [found], _ = ask("cust_001", "sap", customer="cust_002")
    assert [case["title"] for case in found["cases"]] == ["Order PO-77", "Order PO-76", "Order PO-74"]


def test_a_long_list_is_cut_and_says_so(ask, company):
    [found], _ = ask("cust_002", "salesforce")
    assert len(found["cases"]) == 8 and found["more_exist"] is True
    assert len([r for r in company.requests if "query" in r]) == 5  # and not all six pages


def test_exactly_eight_is_a_complete_list(ask, company):
    company.cases = [row for row in company.cases if "o'brien" in row["ContactEmail"]][:8]
    [found], _ = ask("cust_002", "salesforce")
    assert len(found["cases"]) == 8 and found["more_exist"] is False


def test_the_longest_result_stays_under_500_tokens(ask, company):
    company.cases = [{**row, "Subject": "Very long words " * 16, "Status": "An own status of this company " * 8, "IsClosed": False}
                     for row in company.cases]
    [found], _ = ask("cust_002", "salesforce")
    assert len(json.dumps(found)) / 3 < 500  # an estimate: English has about 3 to 4 characters for each token
    assert found["cases"][0]["title"].endswith("...")


def test_no_account_is_an_answer_and_no_error(ask, company):
    [found], _ = ask("cust_003", "jira")
    assert found["cases"] == [] and "no account" in found["note"] and company.requests == []


def test_one_broken_system_does_not_stop_the_others(ask, company):
    company.usage = 100_000
    found, _ = ask("cust_001", "salesforce", "jira")
    assert "could not check" in found[0] and "REQUEST_LIMIT" not in found[0]
    assert len(found[1]["cases"]) == 3


def test_the_whole_way_with_the_mock_of_claude(with_vendors, mock, spans):
    from anthropic import AsyncAnthropic
    from case_tools import ask_cases

    async def go(vendors):
        async with AsyncAnthropic(max_retries=0) as client:
            return await ask_cases(client, vendors, "cust_001", "What is still open in sap and jira?")
    run = with_vendors(go)
    assert run.text == "jira: SUP-40 (To Do), SUP-38 (In Review), SUP-36 (Parked). sap: 1000 (Not started), 998 (In progress), 996 (In progress)."
    assert {s.attributes["resolvedesk.system"] for s in spans("execute_tool find_cases")} == {"jira", "sap"}
