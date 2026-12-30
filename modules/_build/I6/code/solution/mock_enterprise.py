"""Local stand-ins for four SaaS APIs and one SOAP service.

Run: uvicorn mock_enterprise:app --port 9000
They copy only the parts the labs use, not the full products."""
import re
import secrets
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response

app = FastAPI()
TOKENS: dict[str, str] = {}  # session cookie -> CSRF token
STOCK = {"SKU-1": 7}


@app.get("/services/data/v67.0/query")
def sf_query(q: str):
    return {"done": False, "nextRecordsUrl": "/services/data/v67.0/query/abc-1",
            "records": [{"Id": "500A", "Subject": "Charged twice", "Status": "New"}]}


@app.get("/services/data/v67.0/query/{locator}")
def sf_more(locator: str):
    return {"done": True, "records": [
        {"Id": "500B", "Subject": "Late parcel", "Status": "Closed"}]}


@app.get("/api/now/table/incident")
def snow(sysparm_query: str, sysparm_limit: int = 100, sysparm_offset: int = 0):
    rows = [{"sys_id": str(i), "number": f"INC{i}", "short_description": "VPN down",
             "state": "1", "caller_id": "alice" if i < 3 else "bob"} for i in range(5)]
    m = re.search(r"(?:^|\^)caller_id=(\w+)", sysparm_query)
    if m:  # an unknown field is silently ignored, so every row comes back
        rows = [r for r in rows if r["caller_id"] == m[1]]
    return {"result": rows[sysparm_offset:sysparm_offset + sysparm_limit]}


@app.get("/rest/api/3/search/jql")
def jira(jql: str, nextPageToken: str | None = None):
    n = 2 if nextPageToken else 1
    page = {"issues": [{"key": f"SUP-{n}", "fields": {
        "summary": "Login fails", "status": {"name": "To Do"}}}]}
    return page if nextPageToken else {**page, "nextPageToken": "p2"}


@app.get("/sap/opu/odata/sap/API_SALES_ORDER_SRV/")
def sap_token(response: Response):
    session, token = uuid4().hex, secrets.token_hex(8)
    TOKENS[session] = token
    response.set_cookie("SAP_SESSIONID", session)
    response.headers["x-csrf-token"] = token
    return {}


@app.post("/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder", status_code=201)
async def sap_create(request: Request):
    token = TOKENS.get(request.cookies.get("SAP_SESSIONID", ""))
    if not token or request.headers.get("x-csrf-token") != token:
        raise HTTPException(403, "CSRF token validation failed",
                            headers={"x-csrf-token": "Required"})
    return {"d": {"SalesOrder": "1001", **(await request.json())}}


@app.post("/soap/warehouse")
async def soap(request: Request):
    m = re.search(rb"<Sku>(.*?)</Sku>", await request.body())
    sku = m[1].decode() if m else ""
    ok = sku in STOCK
    inner = (f'<GetStockResponse xmlns="http://example.com/warehouse"><Quantity>'
             f"{STOCK[sku]}</Quantity></GetStockResponse>" if ok else
             "<s:Fault><faultcode>s:Client</faultcode>"
             "<faultstring>Unknown SKU</faultstring></s:Fault>")
    return Response('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
                    f"<s:Body>{inner}</s:Body></s:Envelope>",
                    status_code=200 if ok else 500, media_type="text/xml")
