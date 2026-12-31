"""Offline policy simulation. Adapter must enforce an actual I/O deadline."""
from dataclasses import dataclass
from random import Random

@dataclass(frozen=True)
class Reply:
    status: int
    elapsed: float
    retry_after: float | None = None

def call_with_budget(replies, *, safe, budget=8.0, max_attempts=3):
    # TODO (Step 9): Track elapsed time and attempt count; classify outcome and safety; honor Retry-After or jitter; refuse attempts that cannot fit.
    raise NotImplementedError("Complete the production lab TODO")

if __name__ == "__main__":
    assert call_with_budget([Reply(503, 2, 3), Reply(200, 1)], safe=True) == ("ok", 2, 6)
    assert call_with_budget([Reply(429, 2, 10)], safe=True) == ("deadline", 1, 2)
    assert call_with_budget([Reply(504, 2)], safe=False) == ("reconcile", 1, 2)
    assert call_with_budget([Reply(403, 1)], safe=True) == ("stop", 1, 1)
    assert call_with_budget([Reply(200, 9)], safe=True) == ("deadline", 1, 8)
    assert call_with_budget([Reply(503, 1, 0)] * 3, safe=True) == ("attempt_budget", 3, 3)
    print("6 scenarios passed: deadline, retry safety and attempt cap")
