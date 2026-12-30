"""Make code/starter from code/solution. Run it after every change to the solution."""
import shutil
from pathlib import Path

CODE = Path(__file__).resolve().parent / "code"
SOL, OUT = CODE / "solution", CODE / "starter"


def edit(name, *changes):
    """Each change is (start, end, new): replace from start up to, not including, end."""
    s = (SOL / name).read_text()
    for start, end, new in changes:
        assert s.count(start) == 1, (name, start, s.count(start))
        i = s.index(start)
        s = s[:i] + new + s[s.index(end, i + 1):]
    (OUT / name).write_text(s)


OUT.mkdir(exist_ok=True)
EDITED = {"enterprise.py", "case_tools.py", "customer_ids.py"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix in (".py", ".md", ".txt") and path.name not in EDITED:
        shutil.copy(path, OUT)

STOP = '''    raise VendorError("{0}: the adapter is not written yet")
    yield  # makes this function a generator. Remove both lines'''

edit("enterprise.py",
     ('    if not fits:\n', "\n# [/guards]", '''    # TODO step 2: if the row does not fit, raise a VendorError with the name of the system. Do not show the row.'''),
     ('''    return "'" + text.replace(''', "\n\n\nasync def salesforce(", '''    # TODO step 2: put a backslash before each backslash and before each quote. The order matters.
    return "'" + text + "'"'''),
     ('    page = (await vendor.ask("GET", "/services/data/v68.0/query"', "\n# [/salesforce]", '''    # TODO step 2: ask for /services/data/v68.0/query with the parameter q. Check each row, and yield a Case.
    # The address is not case-sensitive, and Subject can be null. Until "done" is true, follow "nextRecordsUrl".
''' + STOP.format("salesforce")),
     ('    valid("[0-9a-f]{32}", caller)  # a ^', "\n# [/servicenow]", '''    # TODO step 3: allow only 32 characters from 0-9 and a-f, with valid(). Then read /api/now/table/incident.
    # sysparm_query: caller_id, active=true, and a fixed order, joined with ^
    # sysparm_fields: all fields that you read or check. sysparm_exclude_reference_link: "true" (gives IDs only)
    # sysparm_limit and sysparm_offset. The last page is reached when the offset is not below the header x-total-count.
    # Check each row: the caller, and active, which is the text "true".
''' + STOP.format("servicenow")),
     ('    valid("[A-Za-z0-9:_-]+", account)', "\n# [/jira]", '''    # TODO step 4: letters, digits and : _ - are allowed. Then read /rest/api/3/search/jql.
    # jql: project SUP, this reporter, statusCategory != Done, newest first. fields: summary,status,reporter
    # Check reporter.accountId and status.statusCategory.key. The next page needs nextPageToken from this page.
''' + STOP.format("jira")),
     ('    valid("[0-9]{1,10}", customer)\n    page', "\n# [/sap]", '''    # TODO step 4: one to ten digits are allowed. Then read {SAP}/A_SalesOrder.
    # $filter: SoldToParty eq '...' and OverallSDProcessStatus ne 'C'. $select, $orderby and $top as in the lesson.
    # The rows are in ["d"]["results"], and the link to the next page is in ["d"]["__next"]. Check both fields.
''' + STOP.format("sap")),
     ('        if found := re.search(r"api-usage=', "\n# [/quota]", '''        # TODO step 6: read both numbers. If only RESERVE is left of the limit, set self.paused_until to PAUSE seconds
        # from now, and write a warning into the log.'''),
     ('    found = (await vendor.ask("GET", f"{SAP}/A_SalesOrder", params={\n        "$filter": f"SoldToParty eq \'{customer}\' and PurchaseOrderByCustomer',
      '    r = await vendor.ask("GET", f"{SAP}/", headers', '''    # TODO step 6: first look for an order of this customer with this reference. If there is one, return its number and
    # False. $select needs SalesOrder and PurchaseOrderByCustomer.
'''),
     ('    r = await vendor.ask("GET", f"{SAP}/", headers={"x-csrf-token": "Fetch"})', "    return r.json()", '''    # TODO step 6: get a token. GET {SAP}/ with the header x-csrf-token: Fetch gives it in the same header.
    r = await vendor.ask("POST", f"{SAP}/A_SalesOrder", json={
        "SalesOrderType": "OR", "SalesOrganization": "1010", "DistributionChannel": "10", "OrganizationDivision": "00",
        "SoldToParty": customer, "PurchaseOrderByCustomer": reference})
'''),
     ("# [helpdesk]", "# [systems]", ""),
     ('    "helpdesk": System(', "}\n# [/systems]", ""))
edit("case_tools.py",
     ("    title = case.title if len", "\n# [/short]", '''    # TODO step 5: id, title and status. Cut the title to TITLE characters, with ... at the end, and the status to STATUS.
    return vars(case)'''),
     ("        if name not in ids:", '\n\n    return [Tool("find_cases"', '''        # TODO step 5: if the customer has no account in this system, say so in "note", with an empty list of cases.
        # Otherwise read at most MOST cases with SYSTEMS[name].cases(vendors[name], ids[name]).
        # aclosing() ends the adapter when you stop early. more_exist is true only if there is really one more.
        return {"cases": [], "more_exist": False}'''))
s = (SOL / "customer_ids.py").read_text()
for gone in (',\n                 "helpdesk": "H-1001"', ', "helpdesk": "H-1002"'):
    assert s.count(gone) == 1, gone
    s = s.replace(gone, "")
(OUT / "customer_ids.py").write_text(s)
