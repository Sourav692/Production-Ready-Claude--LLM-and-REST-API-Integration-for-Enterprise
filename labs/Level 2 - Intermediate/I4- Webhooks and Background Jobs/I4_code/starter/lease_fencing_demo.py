from threading import Lock

class Job:
    def __init__(self):
        self.owner, self.epoch, self.until, self.result = None, 0, 0, None
        self.lock = Lock()

    def claim(self, worker, now, ttl):
        with self.lock:
            if self.result is not None or (self.owner is not None and now < self.until):
                return None
            self.owner, self.until = worker, now + ttl
            self.epoch += 1
            return self.epoch

    def heartbeat(self, worker, epoch, now, ttl):
        # TODO: Conditionally extend only the live current lease.
        raise NotImplementedError("Complete the production lab exercise")

    def commit(self, worker, epoch, now, result):
        # TODO: Enforce current epoch, lease and single commit.
        raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    j = Job()
    a = j.claim("a", 0, 5)
    print(j.heartbeat("a", a, 3, 5))
    b = j.claim("b", 8, 5)
    print(j.commit("a", a, 9, "stale"), j.commit("b", b, 9, "done"))
