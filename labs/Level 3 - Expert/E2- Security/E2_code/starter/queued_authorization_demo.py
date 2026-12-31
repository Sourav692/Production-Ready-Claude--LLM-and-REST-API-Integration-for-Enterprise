from dataclasses import dataclass
from threading import Lock

@dataclass(frozen=True)
class Intent:
    tenant: str
    actor: str
    action: str
    resource: str
    operation: str

class Worker:
    def __init__(self):
        self.allowed, self.done = set(), {}
        self.lock = Lock()

    def grant(self, key):
        with self.lock:
            self.allowed.add(key)

    def revoke(self, key):
        with self.lock:
            self.allowed.discard(key)

    def execute(self, job, approved):
        # TODO: Recheck exact current permissions and approval under the commit lock; deduplicate operation.
        raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    w = Worker()
    j = Intent("A","u1","update","ticket-1","op-1")
    key = ("A","u1","update","ticket-1")
    w.grant(key)
    w.revoke(key)
    print(w.execute(j,True))
    w.grant(key)
    print(w.execute(j,True), w.execute(j,True))
