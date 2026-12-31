from dataclasses import dataclass

@dataclass(frozen=True)
class DeadLetter:
    operation_id: str
    attempt: int
    reason: str

def redrive(item, approved, repaired, authorized, max_attempts=3):
    if item.reason == "unknown":
        return {"decision": "reconcile"}
    if item.reason != "transient" or not repaired:
        return {"decision": "hold"}
    if not approved or not authorized:
        return {"decision": "hold"}
    if item.attempt >= max_attempts:
        return {"decision": "escalate"}
    return {"decision": "enqueue", "operation_id": item.operation_id,
            "attempt_id": f"{item.operation_id}:{item.attempt + 1}"}

if __name__ == "__main__":
    for reason in ("transient", "unknown", "invalid"):
        print(redrive(DeadLetter("refund-7", 1, reason), True, True, True))
