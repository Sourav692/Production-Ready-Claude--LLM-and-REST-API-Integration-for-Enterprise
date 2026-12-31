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
        key = (job.tenant,job.actor,job.action,job.resource)
        with self.lock:
            if key not in self.allowed or not approved:
                return "denied"
            if job.operation in self.done:
                if self.done[job.operation] != key:
                    raise ValueError("operation conflict")
                return "already done"
            self.done[job.operation] = key
            return "committed"

if __name__ == "__main__":
    w = Worker()
    j = Intent("A","u1","update","ticket-1","op-1")
    key = ("A","u1","update","ticket-1")
    w.grant(key)
    w.revoke(key)
    print(w.execute(j,True))
    w.grant(key)
    print(w.execute(j,True), w.execute(j,True))
