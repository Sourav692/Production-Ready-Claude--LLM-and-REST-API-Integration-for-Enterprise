"""Ten tickets through all of Project v1: python try_v1.py

For each ticket: labels, a streamed reply, and one receipt. Then add up the log with cost_report.py."""
import json
import os
from pathlib import Path

import httpx2

URL = os.getenv("RESOLVEDESK_URL", "http://127.0.0.1:9003")
FOLDER = Path("receipts")


def main() -> None:
    truth = json.loads((FOLDER / "truth.json").read_text())
    with httpx2.Client(base_url=URL, headers={"Authorization": f"Bearer {os.environ['RESOLVEDESK_KEY']}"},
                       timeout=100) as http:
        for name, printed in truth.items():
            ticket = {"text": f"I was charged twice for order {printed['order_id']}. The receipt is attached."}
            labels = http.post("/v1/triage", json=ticket)
            reply = http.post("/v1/reply/stream", json=ticket)
            with open(FOLDER / name, "rb") as file:
                check = http.post("/v1/receipts", files={"file": file}, data={"customer_id": printed["customer"]})
            for response in (labels, reply, check):
                response.raise_for_status()
            complete = '"type":"done"' in reply.text.replace(" ", "")
            verdict = check.json()
            print(f"{name:<22}{labels.json()['category']:<10}reply {'complete' if complete else 'BROKEN':<10}"
                  f"{verdict['decision']:<14}{', '.join(verdict['reasons'])}")


if __name__ == "__main__":
    main()
