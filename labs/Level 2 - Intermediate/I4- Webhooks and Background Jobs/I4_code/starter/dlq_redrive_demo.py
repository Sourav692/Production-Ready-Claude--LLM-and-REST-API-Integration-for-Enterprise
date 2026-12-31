from dataclasses import dataclass

@dataclass(frozen=True)
class DeadLetter:
    operation_id: str
    attempt: int
    reason: str

def redrive(item, approved, repaired, authorized, max_attempts=3):
    # TODO: Classify state, check authorization and attempt cap, preserve operation ID.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    for reason in ("transient", "unknown", "invalid"):
        print(redrive(DeadLetter("refund-7", 1, reason), True, True, True))
