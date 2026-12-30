"""Pay one refund for one ticket, without Claude.

python refund_job.py ticket_501 ord_0001 100     pays
python refund_job.py show ord_0001               only looks

Stop it whenever you like and run it again. The same ticket and order give the same key, so it stays one refund."""
import asyncio
import logging
import os
import sys

import httpx

from crm_client import CRMClient, idempotency_key
from tenants import current
from token_client import TokenError, orders_http

TENANT = current().name


async def main(ticket: str, order_id: str, amount: int) -> None:
    async with orders_http(os.getenv("ORDERS_URL", "http://127.0.0.1:9001"), TENANT) as http:
        orders = CRMClient(http)
        if ticket != "show":
            key = idempotency_key(TENANT, ticket, "refund", order_id)
            print(f"key {key[:12]}..., asking for INR {amount}", flush=True)
            refund = await orders.refund(order_id, amount, key)
            print(f"{refund['id']}: INR {refund['amount']} for {order_id}")
        print(f"refunded in total: INR {(await orders.get_order(order_id))['refunded']}")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["show", order_id]:
            job = "show", order_id, 0
        case [ticket, order_id, amount] if amount.isdecimal():
            job = ticket, order_id, int(amount)
        case _:
            sys.exit(__doc__)
    logging.basicConfig(format="%(message)s")
    try:
        asyncio.run(main(*job))
    except (httpx.HTTPError, TokenError) as e:
        status = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else 0
        if 400 <= status < 500 and status != 429:
            sys.exit(f"Refused, nothing was paid by this request: {status} {e.response.text}")
        sys.exit("The outcome is not known. Run the same command again.")
    except KeyboardInterrupt:
        sys.exit("Stopped. The outcome is not known. Run the same command again.")
