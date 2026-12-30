from collections.abc import AsyncIterator
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx


@dataclass
class Case:
    """The only shape the agent sees, whichever system it came from."""
    system: str
    id: str
    title: str
    status: str


def _same_host(base: httpx.URL, link: str) -> str:
    """Follow a server-supplied link only if it stays on the same host."""
    url = urljoin(str(base), link)
    a, b = urlsplit(str(base)), urlsplit(url)
    if (a.scheme, a.netloc) != (b.scheme, b.netloc):
        raise ValueError("Pagination link points to another host")
    return url


async def _get(http: httpx.AsyncClient, url: str, **kw) -> dict:
    r = await http.get(url, **kw)
    r.raise_for_status()
    return r.json()


async def salesforce_cases(http: httpx.AsyncClient, email: str) -> AsyncIterator[Case]:
    safe = email.replace("\\", "\\\\").replace("'", "\\'")  # SOQL injection
    page = await _get(http, "/services/data/v67.0/query", params={
        "q": "SELECT Id, Subject, Status FROM Case "
             f"WHERE SuppliedEmail = '{safe}'"})
    while True:
        for r in page["records"]:
            yield Case("salesforce", r["Id"], r["Subject"] or "", r["Status"])
        if page["done"]:
            return
        page = await _get(http, _same_host(http.base_url, page["nextRecordsUrl"]))


async def servicenow_incidents(http: httpx.AsyncClient, caller_id: str,
                               size: int = 100) -> AsyncIterator[Case]:
    if not caller_id.isalnum():  # '^' would add extra query conditions
        raise ValueError("bad caller id")
    offset = 0
    while True:
        rows = (await _get(http, "/api/now/table/incident", params={
            "sysparm_query": f"caller_id={caller_id}^ORDERBYsys_id",
            "sysparm_fields": "sys_id,number,short_description,state,caller_id",
            "sysparm_exclude_reference_link": "true",
            "sysparm_limit": size, "sysparm_offset": offset}))["result"]
        for r in rows:
            # An invalid condition may be ignored, so check the rows you get back
            if r["caller_id"] != caller_id:
                raise RuntimeError("ServiceNow ignored the filter")
            yield Case("servicenow", r["number"], r["short_description"], r["state"])
        if not rows:
            return
        offset += size


async def jira_issues(http: httpx.AsyncClient, project: str) -> AsyncIterator[Case]:
    if not project.isalnum():
        raise ValueError("bad project key")
    params = {"jql": f'project = "{project}" ORDER BY created DESC',
              "fields": "summary,status", "maxResults": 50}
    while True:
        page = await _get(http, "/rest/api/3/search/jql", params=params)
        for i in page["issues"]:
            f = i["fields"]
            yield Case("jira", i["key"], f["summary"], f["status"]["name"])
        if not page.get("nextPageToken"):
            return
        params["nextPageToken"] = page["nextPageToken"]


async def sap_create_order(http: httpx.AsyncClient, order: dict) -> dict:
    """OData write: fetch a CSRF token, then reuse the same cookies."""
    path = "/sap/opu/odata/sap/API_SALES_ORDER_SRV"
    head = await http.get(f"{path}/", headers={"x-csrf-token": "Fetch"})
    head.raise_for_status()
    r = await http.post(f"{path}/A_SalesOrder", json=order, headers={
        "x-csrf-token": head.headers["x-csrf-token"],
        "Accept": "application/json"})
    r.raise_for_status()
    return r.json()["d"]
