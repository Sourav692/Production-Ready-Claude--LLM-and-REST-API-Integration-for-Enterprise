"""Offline budget ledger. All amounts are integer mock units, not model prices."""
from threading import Lock

class Budget:
    def __init__(self, limit):
        self.limit, self.spent, self.pending, self.settled = limit, 0, {}, {}
        self.lock = Lock()

    def reserve(self, attempt, maximum):
        if maximum <= 0:
            raise ValueError("positive reservation required")
        with self.lock:
            if attempt in self.pending or attempt in self.settled:
                raise ValueError("duplicate attempt ID: do not redispatch")
            if self.spent + sum(self.pending.values()) + maximum > self.limit:
                return False
            self.pending[attempt] = maximum
            return True

    def settle(self, attempt, actual):
        if actual < 0:
            raise ValueError("negative usage")
        with self.lock:
            if attempt in self.settled:
                if self.settled[attempt] != actual:
                    raise ValueError("inconsistent settlement")
                return
            reserved = self.pending.pop(attempt)
            self.spent += actual
            self.settled[attempt] = actual
            if actual > reserved:
                print("ALERT: estimate exceeded; reconcile")
    
    def unknown(self, attempt):
        # Keep funds reserved; in production store the explicit UNKNOWN state.
        with self.lock:
            if attempt not in self.pending:
                raise ValueError("attempt is not pending")

if __name__ == "__main__":
    b = Budget(10_000)
    assert b.reserve("call1", 6_000)
    assert not b.reserve("call2", 6_000)
    b.settle("call1", 4_000)
    b.settle("call1", 4_000)  # duplicate completion must not double-charge
    assert b.reserve("call2", 6_000)
    b.unknown("call2")
    assert not b.reserve("call3", 1)
    b.settle("call2", 5_000)
    assert b.spent == 9_000 and not b.pending
    assert b.reserve("call3", 1_000)
    b.settle("call3", 0)  # only safe when proved no billable dispatch
    print("Budget admission passed: reservation, duplicate settlement and unknown cost")
