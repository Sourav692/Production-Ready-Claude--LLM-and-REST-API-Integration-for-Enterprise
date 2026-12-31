from threading import Lock

class Ledger:
    def __init__(self, limit):
        self.limit, self.rows, self.statements = limit, {}, {}
        self.lock = Lock()

    def reserve(self, request, estimate):
        # TODO: Atomically hold the estimated spend within the limit.
        raise NotImplementedError("Complete the production lab exercise")

    def settle(self, request, statement, actual):
        # TODO: Validate a unique statement, settle its linked reservation once, reject conflicts.
        raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    l = Ledger(100)
    print(l.reserve("r1",80), l.reserve("r2",30))
    print(l.settle("r1","line-1",50), l.settle("r1","line-1",50))
    print(l.reserve("r2",30), sum(l.rows.values()))
