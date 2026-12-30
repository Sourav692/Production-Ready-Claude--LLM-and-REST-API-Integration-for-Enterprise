"""Challenge solution: change an order's status without a lost update.

Run: uvicorn orders_api_challenge:app --port 9001
It adds two routes to the lab's app instead of copying the file."""
import hashlib
from typing import Annotated, Literal

from fastapi import Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from orders_api import Db, OrderV2, app, find_order, to_v2


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "shipped", "delivered", "cancelled"]


def etag(order: OrderV2) -> str:
    """A fingerprint of exactly what the client sees. The quotes are required."""
    return f'"{hashlib.sha256(order.model_dump_json().encode()).hexdigest()[:16]}"'


# The lab's GET has no ETag, so replace that one route with a version that does.
app.router.routes[:] = [r for r in app.router.routes
                        if getattr(r, "path", "") != "/v2/orders/{order_id}"]


@app.get("/v2/orders/{order_id}", response_model=OrderV2)
def get_order_v2(order_id: str, db: Db, response: Response):
    order = to_v2(find_order(db, order_id))
    response.headers["ETag"] = etag(order)
    return order


@app.patch("/v2/orders/{order_id}", response_model=OrderV2)
def change_status(order_id: str, body: StatusIn, db: Db, response: Response,
                  if_match: Annotated[str | None, Header()] = None):
    if if_match is None:
        raise HTTPException(428, "Send If-Match with the ETag you last read")
    db.execute("BEGIN IMMEDIATE")  # nobody can write between the check and the update
    try:
        current = etag(to_v2(find_order(db, order_id)))
        if if_match != current:
            raise HTTPException(412, "Order changed since you read it",
                                headers={"ETag": current})
        db.execute("UPDATE orders SET status = ? WHERE id = ?", (body.status, order_id))
        order = to_v2(find_order(db, order_id))
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    response.headers["ETag"] = etag(order)
    return order
