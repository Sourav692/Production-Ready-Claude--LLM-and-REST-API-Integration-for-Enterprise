"""Enterprise systems behind one shape: the open cases of one customer. And one write: an order in SAP.

python enterprise.py servicenow cust_001        the open cases, without Claude
python enterprise.py order cust_001 RD-1001     create an order in SAP, once for each reference

ENTERPRISE_URL=http://127.0.0.1:9000 connects everything to mock_enterprise.py. Without it, each system needs three
settings of its own, such as SNOW_URL, SNOW_USER and SNOW_SECRET."""
import asyncio
import logging
import os
import re
import sys
import time
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass

import httpx
from opentelemetry.trace import SpanKind

from crm_client import CRMClient
from customer_ids import IDS
from token_client import BearerAuth, TokenCache, TokenError
from tracing import failed, note, span

log = logging.getLogger("resolvedesk.enterprise")


# [shape]
@dataclass(frozen=True)
class Case:
    """The only shape the agent sees, whichever system it came from. status is the word of that system."""
    system: str
    id: str
    title: str
    status: str


@dataclass(frozen=True)
class System:
    """All that the rest of ResolveDesk has to know about one system."""
    about: str  # Claude reads this
    cases: Callable[["Vendor", str], AsyncIterator[Case]]  # the adapter: (client, ID of the customer there)
    env: str  # the settings are <env>_URL, <env>_USER and <env>_SECRET
    token_path: str = ""  # OAuth with client credentials. Empty: user and secret with every request
# [/shape]


# [vendor]
class VendorError(RuntimeError):
    """Holds the system, the status and an error code. Never the URL: it contains the query, and so the customer."""


class Vendor(CRMClient):
    """The client of one system. Repeats like CRMClient, watches the quota, and keeps customers out of the logs."""
    RESERVE = 0.1  # the share of the quota that we leave to all other integrations of the company
    PAUSE = 300  # seconds without a request, once we are in the reserve

    def __init__(self, http: httpx.AsyncClient, name: str, clock: Callable[[], float] = time.monotonic):
        super().__init__(http, max_attempts=3)
        self.name, self.clock, self.paused_until = name, clock, 0.0

    async def ask(self, method: str, path: str, **kw) -> httpx.Response:
        if self.clock() < self.paused_until:
            raise VendorError(f"{self.name}: paused, the rest of the quota belongs to others")
        try:
            r = await self._request(method, path, **kw)
        except httpx.HTTPStatusError as e:
            code = re.search(r'"errorCode": ?"([A-Z_]+)"', e.response.text)
            reason = code[1] if code else e.response.headers.get("ratelimit-reason", "")
            if reason == "REQUEST_LIMIT_EXCEEDED":
                self.paused_until = self.clock() + self.PAUSE
            raise VendorError(f"{self.name}: status {e.response.status_code} {reason}".strip()) from None
        self.watch(r.headers.get("sforce-limit-info", ""))
        return r

    async def follow(self, link: str) -> httpx.Response:
        """The next page. The server wrote this link, so we take the path and the query and never the host:
        our login must not travel to another one."""
        url = httpx.URL(link)
        return await self.ask("GET", url.path, params=url.params)
# [/vendor]

# [quota]
    def watch(self, usage: str) -> None:
        """Salesforce sends api-usage=10018/100000: the requests of the whole company in 24 hours, not only ours."""
        if found := re.search(r"api-usage=(\d+)/(\d+)", usage):
            used, limit = int(found[1]), int(found[2])
            if used >= limit * (1 - self.RESERVE):
                self.paused_until = self.clock() + self.PAUSE
                log.warning("%s quota used=%d limit=%d, pausing for %d s", self.name, used, limit, self.PAUSE)
# [/quota]

    async def _attempt(self, method: str, url: str, attempt: int, **kw) -> httpx.Response:
        """A span with the name of the system. No traceparent: our trace is no business of theirs."""
        with span(f"{method} {self.name}", {"http.request.method": method,
                                            "http.request.resend_count": attempt - 1 or None}, SpanKind.CLIENT):
            r = await self.http.request(method, url, **kw)
            note({"http.response.status_code": r.status_code})
            if r.is_error:
                failed(str(r.status_code))
            return r


# [guards]
def valid(pattern: str, value: str) -> str:
    """Before a value goes into a query. The message does not show it."""
    if not re.fullmatch(pattern, value):
        raise VendorError("an ID has the wrong form, so nothing was asked")
    return value


def check(fits: bool, system: str) -> None:
    """After the answer. One row that we did not ask for means that the filter did not work."""
    if not fits:
        raise VendorError(f"{system}: a row does not match the filter, so no row can be trusted")
# [/guards]


# [salesforce]
def soql(text: str) -> str:
    """A string for SOQL. The backslash first, or it would escape our own backslashes."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


async def salesforce(vendor: Vendor, email: str) -> AsyncIterator[Case]:
    query = ("SELECT Id, Subject, Status, IsClosed, ContactEmail FROM Case "
             f"WHERE ContactEmail = {soql(email)} AND IsClosed = false ORDER BY CreatedDate DESC, Id")
    page = (await vendor.ask("GET", "/services/data/v68.0/query", params={"q": query})).json()
    while True:
        for row in page["records"]:
            check(row["ContactEmail"].lower() == email.lower() and row["IsClosed"] is False, "salesforce")
            yield Case("salesforce", row["Id"], row["Subject"] or "", row["Status"])
        if page["done"]:
            return
        page = (await vendor.follow(page["nextRecordsUrl"])).json()
# [/salesforce]


# [servicenow]
STATES = {"1": "New", "2": "In Progress", "3": "On Hold", "6": "Resolved"}


async def servicenow(vendor: Vendor, caller: str, size: int = 20) -> AsyncIterator[Case]:
    valid("[0-9a-f]{32}", caller)  # a ^ would add another condition
    offset, total = 0, 1
    while offset < total:
        r = await vendor.ask("GET", "/api/now/table/incident", params={
            "sysparm_query": f"caller_id={caller}^active=true^ORDERBYDESCsys_created_on^ORDERBYsys_id",
            "sysparm_fields": "number,short_description,state,active,caller_id",
            "sysparm_exclude_reference_link": "true", "sysparm_limit": size, "sysparm_offset": offset})
        for row in r.json()["result"]:
            check(row["caller_id"] == caller and row["active"] == "true", "servicenow")  # "true" is a text here
            yield Case("servicenow", row["number"], row["short_description"],
                       STATES.get(row["state"], f"state {row['state']}"))
        total = int(r.headers["x-total-count"])  # counts the rows that we may not see, too
        offset += size  # by the limit, not by the number of rows that arrived
# [/servicenow]


# [jira]
async def jira(vendor: Vendor, account: str) -> AsyncIterator[Case]:
    valid("[A-Za-z0-9:_-]+", account)
    params = {"jql": f'project = "SUP" AND reporter = "{account}" AND statusCategory != Done ORDER BY created DESC',
              "fields": "summary,status,reporter", "maxResults": 50}  # without fields, Jira sends only IDs
    while True:
        page = (await vendor.ask("GET", "/rest/api/3/search/jql", params=params)).json()
        for issue in page["issues"]:
            f = issue["fields"]
            check(f["reporter"]["accountId"] == account and f["status"]["statusCategory"]["key"] != "done", "jira")
            yield Case("jira", issue["key"], f["summary"], f["status"]["name"])
        if not page.get("nextPageToken"):
            return
        params["nextPageToken"] = page["nextPageToken"]
# [/jira]


# [sap]
SAP = "/sap/opu/odata/sap/API_SALES_ORDER_SRV"
PROGRESS = {"A": "Not started", "B": "In progress"}


async def sap(vendor: Vendor, customer: str) -> AsyncIterator[Case]:
    valid("[0-9]{1,10}", customer)
    page = (await vendor.ask("GET", f"{SAP}/A_SalesOrder", params={
        "$filter": f"SoldToParty eq '{customer}' and OverallSDProcessStatus ne 'C'",  # C: completed
        "$select": "SalesOrder,PurchaseOrderByCustomer,SoldToParty,OverallSDProcessStatus",
        "$orderby": "SalesOrder desc", "$top": 50})).json()["d"]
    while True:
        for row in page["results"]:
            state = row["OverallSDProcessStatus"]
            check(row["SoldToParty"] == customer and state != "C", "sap")
            yield Case("sap", row["SalesOrder"], f"Order {row['PurchaseOrderByCustomer']}",
                       PROGRESS.get(state, f"status {state!r}"))
        if not page.get("__next"):
            return
        page = (await vendor.follow(page["__next"])).json()["d"]
# [/sap]


# [write]
async def sap_order_once(vendor: Vendor, customer: str, reference: str) -> tuple[str, bool]:
    """Gives the number of the order, and whether it is new. After an error, call it again with the same reference."""
    valid("[0-9]{1,10}", customer), valid("[A-Z0-9-]{1,35}", reference)
    found = (await vendor.ask("GET", f"{SAP}/A_SalesOrder", params={
        "$filter": f"SoldToParty eq '{customer}' and PurchaseOrderByCustomer eq '{reference}'",
        "$select": "SalesOrder,PurchaseOrderByCustomer"})).json()["d"]["results"]
    if found:
        check(found[0]["PurchaseOrderByCustomer"] == reference, "sap")
        return found[0]["SalesOrder"], False

    r = await vendor.ask("GET", f"{SAP}/", headers={"x-csrf-token": "Fetch"})  # httpx keeps the cookies
    r = await vendor.ask("POST", f"{SAP}/A_SalesOrder", headers={"x-csrf-token": r.headers["x-csrf-token"]}, json={
        "SalesOrderType": "OR", "SalesOrganization": "1010", "DistributionChannel": "10", "OrganizationDivision": "00",
        "SoldToParty": customer, "PurchaseOrderByCustomer": reference})
    return r.json()["d"]["SalesOrder"], True
# [/write]


# [helpdesk]
async def helpdesk(vendor: Vendor, customer: str) -> AsyncIterator[Case]:
    valid("H-[0-9]+", customer)
    r = await vendor.ask("GET", "/helpdesk/v1/tickets", params={"customer": customer, "state": "open"})
    while True:
        for row in r.json():
            check(row["customer"] == customer and row["state"] == "open", "helpdesk")
            yield Case("helpdesk", str(row["id"]), row["headline"], row["step"])
        if "next" not in r.links:
            return
        r = await vendor.follow(r.links["next"]["url"])
# [/helpdesk]


# [systems]
SYSTEMS = {
    "salesforce": System("complaints and questions to customer service", salesforce, "SF", "/services/oauth2/token"),
    "servicenow": System("problems with a login, a device or the network", servicenow, "SNOW"),
    "jira": System("bugs in the app and in the shop that developers work on", jira, "JIRA"),
    "sap": System("business orders, with their progress", sap, "SAP"),
    "helpdesk": System("questions about deliveries and returns", helpdesk, "HELPDESK"),
}
# [/systems]


# [connect]
@asynccontextmanager
async def connect(names: Iterable[str] = ()) -> AsyncIterator[dict[str, Vendor]]:
    """One logged-in client for each system, or only for some. Each login is made for us and may do very little."""
    lab, vendors = os.getenv("ENTERPRISE_URL"), {}
    async with AsyncExitStack() as stack:
        for name in names or SYSTEMS:
            system = SYSTEMS[name]
            if lab:
                url, user, secret = lab, f"{name}-user", "lab-only"
            else:  # a missing setting stops the program here, and not with the first customer
                url, user, secret = (os.environ[f"{system.env}_{part}"] for part in ("URL", "USER", "SECRET"))
            auth = (user, secret)
            if system.token_path:
                login = await stack.enter_async_context(httpx.AsyncClient(base_url=url, timeout=5))
                auth = BearerAuth(TokenCache(login, user, secret, path=system.token_path, lifetime=900), url)
            http = httpx.AsyncClient(base_url=url, timeout=5, auth=auth, headers={"Accept": "application/json"})
            vendors[name] = Vendor(await stack.enter_async_context(http), name)
        yield vendors
# [/connect]


async def main(args: list[str]) -> None:
    match args:
        case ["order", customer, reference]:
            async with connect(["sap"]) as vendors:
                number, new = await sap_order_once(vendors["sap"], IDS[customer]["sap"], reference)
            print(f"SAP order {number}, {'created now' if new else 'it was there already'}")
        case [name, customer] if name in SYSTEMS:
            count = 0
            async with connect([name]) as vendors:
                async for case in SYSTEMS[name].cases(vendors[name], IDS[customer][name]):
                    print(f"{case.id:<12}{case.status:<21}{case.title}")
                    count += 1
            print(f"{count} open")
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    logging.basicConfig(format="%(message)s")
    try:
        asyncio.run(main(sys.argv[1:]))
    except KeyError as e:
        sys.exit(f"Not found: {e}. A setting, a customer, or an account of this customer is missing.")
    except (VendorError, TokenError, httpx.TransportError) as e:
        sys.exit(f"Stopped: {e}")
