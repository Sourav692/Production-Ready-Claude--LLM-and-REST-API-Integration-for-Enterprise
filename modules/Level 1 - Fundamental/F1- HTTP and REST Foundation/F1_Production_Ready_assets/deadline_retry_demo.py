"""Offline policy simulation. Adapter must enforce an actual I/O deadline."""
from dataclasses import dataclass
from random import Random

@dataclass(frozen=True)
class Reply:
    status: int
    elapsed: float
    retry_after: float | None = None

def call_with_budget(replies, *, safe, budget=8.0, max_attempts=3):
    now, rng = 0.0, Random(42)
    for attempt, reply in enumerate(replies, 1):
        assert now < budget
        if reply.elapsed >= budget - now:
            return ("deadline", attempt, budget)
        now += reply.elapsed
        if 200 <= reply.status < 300:
            return ("ok", attempt, now)
        if not safe:
            return ("reconcile" if reply.status in {408, 500, 502, 503, 504}
                    else "stop", attempt, now)
        if reply.status not in {408, 429, 500, 502, 503, 504}:
            return ("stop", attempt, now)
        if attempt >= max_attempts:
            return ("attempt_budget", attempt, now)
        delay = (max(0.0, reply.retry_after)
                 if reply.retry_after is not None
                 else rng.uniform(0, min(2.0, 0.25 * 2 ** (attempt - 1))))
        if delay + 0.5 >= budget - now:
            return ("deadline", attempt, now)
        now += delay
    raise AssertionError("supply a reply for every scheduled attempt")

if __name__ == "__main__":
    assert call_with_budget([Reply(503, 2, 3), Reply(200, 1)], safe=True) == ("ok", 2, 6)
    assert call_with_budget([Reply(429, 2, 10)], safe=True) == ("deadline", 1, 2)
    assert call_with_budget([Reply(504, 2)], safe=False) == ("reconcile", 1, 2)
    assert call_with_budget([Reply(403, 1)], safe=True) == ("stop", 1, 1)
    assert call_with_budget([Reply(200, 9)], safe=True) == ("deadline", 1, 8)
    assert call_with_budget([Reply(503, 1, 0)] * 3, safe=True) == ("attempt_budget", 3, 3)
    print("6 scenarios passed: deadline, retry safety and attempt cap")
