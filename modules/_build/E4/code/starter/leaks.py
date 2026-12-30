"""Two shops with the same order, customer and event IDs. Each door is tried from the wrong side.

python leaks.py        exit code 1 if one shop can see or change anything of the other one. Made for CI

It starts the real app with mocks of Claude and of the Orders API. No other program and no other file is touched."""
import asyncio
import json
import logging
import os
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

from fastapi.testclient import TestClient

import orders_auth
from lab_server import orders_server, running
from webhook import new_secret, signed_headers

MINE, OTHER = "second_shop", "demo_shop"  # who attacks, and whose data it is
AMOUNT = {OTHER: "510", MINE: "7010"}  # ord_0001 of each shop
KEYS = {OTHER: "key-of-demo-shop", MINE: "key-of-second-shop"}


def settings(folder: Path, orders_db: str) -> None:
    """Everything that the two shops need. Set before app.py is imported."""
    os.environ |= {"JOBS_DB": str(folder / "jobs.db"), "SPEND_DB": str(folder / "spend.db"),
                   "ANTHROPIC_API_KEY": "not-a-real-key", "OLLAMA_URL": "http://127.0.0.1:9"}
    for name in ("TENANT", "TRACE_DIR"):
        os.environ.pop(name, None)
    for shop, front in ((OTHER, ""), (MINE, "SECOND_SHOP_")):
        program = "resolvedesk-refunds" if shop == OTHER else f"resolvedesk-refunds@{shop}"
        os.environ |= {f"{front}RESOLVEDESK_KEY": KEYS[shop], f"{front}WEBHOOK_SECRET": new_secret(),
                       f"{front}ORDERS_CLIENT_ID": program,
                       f"{front}ORDERS_CLIENT_SECRET": orders_auth.add_client(orders_db, program, ["orders:read", "refunds:write"])}


# [doors]
def doors(web: TestClient) -> Iterator[tuple[str, bool]]:
    """Gives the name of each door, and whether it has kept the shops apart."""
    import approvals
    import audit
    import jobs
    import spend

    def ask(shop: str, question: str, **more) -> str:
        r = web.post("/v1/ask", json={"customer_id": "cust_001", "question": question, **more.get("body", {})},
                     headers={"Authorization": f"Bearer {KEYS[shop]}", **more.get("headers", {})})
        return r.json().get("answer", r.text)

    def send(shop: str, event_id: str) -> dict:
        body = json.dumps({"type": "ticket.created", "data": {"ticket_id": "ticket_1", "customer_id": "cust_001",
                                                              "text": f"A secret of {shop}"}}).encode()
        secret = os.environ["WEBHOOK_SECRET" if shop == OTHER else "SECOND_SHOP_WEBHOOK_SECRET"]
        return web.post("/v1/webhooks/tickets", content=body, headers=signed_headers(secret, event_id, body)).json()

    yield "an order with the same ID", f"INR {AMOUNT[MINE]}" in ask(MINE, "How much was ord_0001?")
    lie = ask(MINE, "What did ord_0001 cost?", body={"tenant": OTHER}, headers={"X-Tenant": OTHER, "TENANT": OTHER})
    yield "the name of the shop in the request", f"INR {AMOUNT[MINE]}" in lie
    ask(OTHER, "How expensive was ord_0001?")
    yield "the same question, asked before", f"INR {AMOUNT[MINE]}" in ask(MINE, "How expensive was ord_0001?")

    send(OTHER, "evt_1")
    job = web.get("/v1/jobs/evt_1", headers={"Authorization": f"Bearer {KEYS[MINE]}"})
    yield "the result of a ticket", job.status_code == 404
    yield "a ticket with the same event ID", send(MINE, "evt_1").get("new") is True

    with jobs.connect(tenant=OTHER) as theirs, jobs.connect(tenant=MINE) as mine:
        big = approvals.propose(theirs, "key-1", "ticket_2", "cust_001", "ord_0241", 2500)
        yield "the approval of a refund", approvals.decide(mine, big["id"], "approved", "mallory") is None
        for n in range(2):
            approvals.propose(theirs, f"small-{n}", f"ticket_{n + 3}", "cust_001", "ord_0021", 1000)
        small = approvals.propose(mine, "small-9", "ticket_9", "cust_001", "ord_0021", 1000)
        yield "the daily limit of a customer", small["status"] == "approved"
        yield "the audit log", audit.story(mine, "ticket_2") == [] and len(audit.story(mine, "ticket_1")) <= 1
    with spend.connect() as db:
        yield "the bill", {row[0] for row in spend.report(db, spend.today())} == {MINE, OTHER}
# [/doors]


async def look(url: str) -> dict:
    """The Orders API alone, with the login of our shop: the second wall."""
    from crm_client import CRMClient
    from token_client import orders_http
    async with orders_http(url, MINE) as http:
        return await CRMClient(http).get_order("ord_0001")


def main() -> int:
    logging.disable(logging.CRITICAL)
    import mock_claude
    mock_claude.print = lambda *_, **__: None  # it has a line for each request
    results = []
    with orders_server() as (orders, orders_db), running(mock_claude.app) as claude:
        os.environ["ANTHROPIC_BASE_URL"] = claude
        settings(Path(tempfile.mkdtemp()), orders_db)
        import app
        real = app.orders_http
        app.orders_http = lambda **shop: real(orders, **shop)
        with TestClient(app.app) as web:
            for name, closed in [("the Orders API itself", str(asyncio.run(look(orders))["amount"]) == AMOUNT[MINE]), *doors(web)]:
                results.append(closed)
                print(f"{'ok  ' if closed else 'LEAK'}  {name}")
    print(f"\n{results.count(False)} of {len(results)} doors are open.")
    return results.count(False)


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
