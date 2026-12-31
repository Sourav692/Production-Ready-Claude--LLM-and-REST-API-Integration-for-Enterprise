"""Offline budget ledger. All amounts are integer mock units, not model prices."""
from threading import Lock

class Budget:
    def __init__(self, limit):
        self.limit, self.spent, self.pending, self.settled = limit, 0, {}, {}
        self.lock = Lock()

    def reserve(self, attempt, maximum):
        # TODO (Step 8): Validate and reserve atomically; reject duplicate attempt IDs and insufficient funds.
        raise NotImplementedError("Complete the production lab TODO")

    def settle(self, attempt, actual):
        # TODO (Step 8): Settle actual usage once; reject inconsistent duplicates and alert on overruns.
        raise NotImplementedError("Complete the production lab TODO")
    
    def unknown(self, attempt):
        # Keep funds reserved; in production store the explicit UNKNOWN state.
        # TODO (Step 8): Keep an uncertain attempt reserved; reject an unknown ID.
        raise NotImplementedError("Complete the production lab TODO")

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
