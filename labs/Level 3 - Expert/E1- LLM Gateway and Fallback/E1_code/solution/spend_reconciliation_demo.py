from threading import Lock

class Ledger:
    def __init__(self, limit):
        self.limit, self.rows, self.statements = limit, {}, {}
        self.lock = Lock()

    def reserve(self, request, estimate):
        if type(estimate) is not int or estimate <= 0:
            raise ValueError("estimate")
        with self.lock:
            if request in self.rows:
                raise ValueError("duplicate request")
            if sum(self.rows.values()) + estimate > self.limit:
                return False
            self.rows[request] = estimate
            return True

    def settle(self, request, statement, actual):
        if type(actual) is not int or actual < 0:
            raise ValueError("usage")
        with self.lock:
            if statement in self.statements:
                if self.statements[statement] != (request, actual):
                    raise ValueError("statement conflict")
                return "replay"
            if request not in self.rows or any(r == request for r, _ in self.statements.values()):
                raise ValueError("unknown or already settled")
            self.rows[request] = actual
            self.statements[statement] = (request, actual)
            return "settled"

if __name__ == "__main__":
    l = Ledger(100)
    print(l.reserve("r1",80), l.reserve("r2",30))
    print(l.settle("r1","line-1",50), l.settle("r1","line-1",50))
    print(l.reserve("r2",30), sum(l.rows.values()))
