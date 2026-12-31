from dataclasses import dataclass, replace

@dataclass(frozen=True)
class Proposal:
    tenant_id: str
    customer_id: str
    order_id: str
    currency: str
    amount_cents: int
    order_version: int

@dataclass(frozen=True)
class OrderSnapshot:
    tenant_id: str
    customer_id: str
    order_id: str
    currency: str
    remaining_cents: int
    version: int
    refundable: bool

def preflight(p, approved, current):
    # Inputs are loaded by trusted, authenticated application code.
    # approved represents the exact proposal tied to a valid approval.
    if approved != p:
        return "REVIEW_REQUIRED"
    if current is None:
        return "BLOCK_NO_FRESH_STATE"
    if (p.tenant_id, p.customer_id, p.order_id, p.currency) != (
        current.tenant_id, current.customer_id,
        current.order_id, current.currency
    ):
        return "BLOCK_BINDING_MISMATCH"
    if not current.refundable or type(p.amount_cents) is not int:
        return "BLOCK_INELIGIBLE"
    if not 0 < p.amount_cents <= current.remaining_cents:
        return "BLOCK_AMOUNT"
    if p.order_version != current.version:
        return "REVIEW_STALE_STATE"
    return "ELIGIBLE_FOR_CONDITIONAL_WRITE"

if __name__ == "__main__":
    p = Proposal("tenant-a", "cust-7", "ord_0001", "USD", 500, 7)
    approved = p
    fresh = OrderSnapshot("tenant-a", "cust-7", "ord_0001",
                          "USD", 1200, 7, True)
    assert preflight(p, approved, fresh) == "ELIGIBLE_FOR_CONDITIONAL_WRITE"
    stale = replace(fresh, remaining_cents=300, version=8)
    assert preflight(p, approved, stale) == "BLOCK_AMOUNT"
    assert preflight(p, approved, replace(fresh, version=8)) == "REVIEW_STALE_STATE"
    assert preflight(p, None, fresh) == "REVIEW_REQUIRED"
    assert preflight(p, approved, None) == "BLOCK_NO_FRESH_STATE"
    assert preflight(p, approved, replace(fresh, tenant_id="tenant-b")) == "BLOCK_BINDING_MISMATCH"
    invalid = replace(p, amount_cents=5000)
    assert preflight(invalid, invalid, fresh) == "BLOCK_AMOUNT"
    print("Financial preconditions: unchanged allowed; stale and invalid blocked")
