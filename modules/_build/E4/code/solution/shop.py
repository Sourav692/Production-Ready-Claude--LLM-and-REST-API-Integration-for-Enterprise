"""The other side: a pretend shop that sends tickets to ResolveDesk and gets the results.

python shop.py secret                                       make a secret for signatures
python shop.py send ticket_701 "Where is ord_0001?"         send ticket.created, up to three times
python shop.py send ticket_701 "..." --times 5              send the same event five times
python shop.py poll evt_ticket_701                          ask for the result until it is there
python shop.py ask "Where is ord_0001?"                     ask at once, without a ticket
python -m uvicorn shop:app --port 9004                      receive callbacks

TENANT=second_shop says which shop we pretend to be, with its key and its secrets.
SHOP_PLAN="refuse lose": the first callback gets 503. The second is worked on, but its answer is a 500."""
import argparse
import json
import os
import sys
import time

import httpx
from fastapi import FastAPI, HTTPException, Request

from tenants import current, setting
from webhook import new_secret, signed_headers, verify

URL = os.getenv("RESOLVEDESK_URL", "http://127.0.0.1:9003")
app = FastAPI()
app.state.plan = os.getenv("SHOP_PLAN", "").split()
app.state.processed = {}  # webhook-id: event. A real shop has a table with a primary key
app.state.arrived = 0


# [receive]
@app.post("/callbacks")
async def receive(request: Request) -> dict:
    body, event_id, state = await request.body(), request.headers.get("webhook-id"), request.app.state
    if not verify(setting(current().name, "CALLBACK_SECRET"), request.headers, body):
        raise HTTPException(401)
    state.arrived += 1
    plan = state.plan.pop(0) if state.plan else "ok"
    if plan == "refuse":
        print(f"callback {event_id[:9]} arrived, refused", flush=True)
        raise HTTPException(503)
    new = event_id not in state.processed
    if new:
        state.processed[event_id] = json.loads(body)
    print(f"callback {event_id[:9]} arrived, {'processed' if new else 'known, ignored'}", flush=True)
    if plan == "lose":
        raise HTTPException(500)  # the work is done, but the sender cannot know it
    return {"new": new}
# [/receive]


@app.get("/processed")
async def processed(request: Request) -> dict:
    return {"arrived": request.app.state.arrived, "processed": list(request.app.state.processed.values())}


# [send]
def send(http: httpx.Client, args: argparse.Namespace) -> bool:
    """Like a real sender: short patience, and the same event again if there is no 2xx."""
    body = json.dumps({"type": args.type, "data": {"ticket_id": args.ticket, "customer_id": args.customer,
                                                   "text": args.text, "version": args.version}},
                      separators=(",", ":")).encode()  # without spaces, like most senders
    secret = new_secret() if args.forged else setting(current().name, "WEBHOOK_SECRET")
    for attempt in range(1, 4):
        start = time.monotonic()
        try:
            r = http.post("/v1/webhooks/tickets", content=body, timeout=args.patience,
                          headers=signed_headers(secret, args.event, body, time.time() - args.age))
            said, ok = f"{r.status_code} {r.text}", r.is_success
        except httpx.HTTPError as e:
            said, ok = type(e).__name__, False
        print(f"delivery {attempt} of {args.event}: {said} after {time.monotonic() - start:.1f} s")
        if ok:
            return True
        time.sleep(1)
    return False
# [/send]


# [poll]
def with_key(http: httpx.Client) -> httpx.Client:
    http.headers["Authorization"] = f"Bearer {setting(current().name, 'RESOLVEDESK_KEY').split(',')[0]}"
    return http


def poll(http: httpx.Client, event_id: str) -> None:
    while True:
        r = http.get(f"/v1/jobs/{event_id}")
        if not r.is_success:
            sys.exit(f"{r.status_code} {r.text}")
        job = r.json()
        print(json.dumps(job, ensure_ascii=False))
        if job["status"] in ("done", "dead"):
            return
        time.sleep(float(r.headers["retry-after"]))
# [/poll]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_subparsers(dest="what", required=True)
    what.add_parser("secret")
    what.add_parser("poll").add_argument("event")
    a = what.add_parser("ask")
    a.add_argument("question")
    a.add_argument("--customer", default="cust_001")
    s = what.add_parser("send")
    s.add_argument("ticket")
    s.add_argument("text", nargs="?", default="")
    s.add_argument("--customer", default="cust_001")
    s.add_argument("--type", default="ticket.created")
    s.add_argument("--version", type=int, default=1)
    s.add_argument("--event", help="the event ID. Default: evt_ and the ticket")
    s.add_argument("--times", type=int, default=1)
    s.add_argument("--patience", type=float, default=5, help="seconds until the sender gives up on one delivery")
    s.add_argument("--forged", action="store_true", help="sign with a wrong secret")
    s.add_argument("--age", type=int, default=0, help="seconds since the signature was made")
    args = parser.parse_args()
    if args.what == "secret":
        sys.exit(print(new_secret()))
    with httpx.Client(base_url=URL) as client:
        if args.what == "poll":
            poll(with_key(client), args.event)
        elif args.what == "ask":
            r = with_key(client).post("/v1/ask", json={"customer_id": args.customer, "question": args.question}, timeout=90)
            print(r.json()["answer"] if r.is_success else f"{r.status_code} {r.text}")
        else:
            args.event = args.event or f"evt_{args.ticket}"
            sys.exit(0 if all([send(client, args) for _ in range(args.times)]) else 1)
