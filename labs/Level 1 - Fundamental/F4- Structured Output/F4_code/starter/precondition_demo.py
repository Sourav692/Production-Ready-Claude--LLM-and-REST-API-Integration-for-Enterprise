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
    # TODO (Step 11): Check exact approval, fresh authoritative snapshot, tenant/customer/order/currency binding, eligibility, integer amount, balance and version. Return the matching disposition.
    raise NotImplementedError("Complete the production lab TODO")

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
