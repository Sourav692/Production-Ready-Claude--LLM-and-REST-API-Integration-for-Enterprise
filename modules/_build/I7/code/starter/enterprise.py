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
        # TODO step 6: read both numbers. If only RESERVE is left of the limit, set self.paused_until to PAUSE seconds
        # from now, and write a warning into the log.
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
    # TODO step 2: if the row does not fit, raise a VendorError with the name of the system. Do not show the row.
# [/guards]


# [salesforce]
def soql(text: str) -> str:
    """A string for SOQL. The backslash first, or it would escape our own backslashes."""
    # TODO step 2: put a backslash before each backslash and before each quote. The order matters.
    return "'" + text + "'"


async def salesforce(vendor: Vendor, email: str) -> AsyncIterator[Case]:
    query = ("SELECT Id, Subject, Status, IsClosed, ContactEmail FROM Case "
             f"WHERE ContactEmail = {soql(email)} AND IsClosed = false ORDER BY CreatedDate DESC, Id")
    # TODO step 2: ask for /services/data/v68.0/query with the parameter q. Check each row, and yield a Case.
    # The address is not case-sensitive, and Subject can be null. Until "done" is true, follow "nextRecordsUrl".
    raise VendorError("salesforce: the adapter is not written yet")
    yield  # makes this function a generator. Remove both lines
# [/salesforce]


# [servicenow]
STATES = {"1": "New", "2": "In Progress", "3": "On Hold", "6": "Resolved"}


async def servicenow(vendor: Vendor, caller: str, size: int = 20) -> AsyncIterator[Case]:
    # TODO step 3: allow only 32 characters from 0-9 and a-f, with valid(). Then read /api/now/table/incident.
    # sysparm_query: caller_id, active=true, and a fixed order, joined with ^
    # sysparm_fields: all fields that you read or check. sysparm_exclude_reference_link: "true" (gives IDs only)
    # sysparm_limit and sysparm_offset. The last page is reached when the offset is not below the header x-total-count.
    # Check each row: the caller, and active, which is the text "true".
    raise VendorError("servicenow: the adapter is not written yet")
    yield  # makes this function a generator. Remove both lines
# [/servicenow]


# [jira]
async def jira(vendor: Vendor, account: str) -> AsyncIterator[Case]:
    # TODO step 4: letters, digits and : _ - are allowed. Then read /rest/api/3/search/jql.
    # jql: project SUP, this reporter, statusCategory != Done, newest first. fields: summary,status,reporter
    # Check reporter.accountId and status.statusCategory.key. The next page needs nextPageToken from this page.
    raise VendorError("jira: the adapter is not written yet")
    yield  # makes this function a generator. Remove both lines
# [/jira]


# [sap]
SAP = "/sap/opu/odata/sap/API_SALES_ORDER_SRV"
PROGRESS = {"A": "Not started", "B": "In progress"}


async def sap(vendor: Vendor, customer: str) -> AsyncIterator[Case]:
    # TODO step 4: one to ten digits are allowed. Then read {SAP}/A_SalesOrder.
    # $filter: SoldToParty eq '...' and OverallSDProcessStatus ne 'C'. $select, $orderby and $top as in the lesson.
    # The rows are in ["d"]["results"], and the link to the next page is in ["d"]["__next"]. Check both fields.
    raise VendorError("sap: the adapter is not written yet")
    yield  # makes this function a generator. Remove both lines
# [/sap]


# [write]
async def sap_order_once(vendor: Vendor, customer: str, reference: str) -> tuple[str, bool]:
    """Gives the number of the order, and whether it is new. After an error, call it again with the same reference."""
    valid("[0-9]{1,10}", customer), valid("[A-Z0-9-]{1,35}", reference)
    # TODO step 6: first look for an order of this customer with this reference. If there is one, return its number and
    # False. $select needs SalesOrder and PurchaseOrderByCustomer.
    # TODO step 6: get a token. GET {SAP}/ with the header x-csrf-token: Fetch gives it in the same header.
    r = await vendor.ask("POST", f"{SAP}/A_SalesOrder", json={
        "SalesOrderType": "OR", "SalesOrganization": "1010", "DistributionChannel": "10", "OrganizationDivision": "00",
        "SoldToParty": customer, "PurchaseOrderByCustomer": reference})
    return r.json()["d"]["SalesOrder"], True
# [/write]


# [systems]
SYSTEMS = {
    "salesforce": System("complaints and questions to customer service", salesforce, "SF", "/services/oauth2/token"),
    "servicenow": System("problems with a login, a device or the network", servicenow, "SNOW"),
    "jira": System("bugs in the app and in the shop that developers work on", jira, "JIRA"),
    "sap": System("business orders, with their progress", sap, "SAP"),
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
