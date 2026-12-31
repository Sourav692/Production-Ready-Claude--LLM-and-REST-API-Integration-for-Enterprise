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
        with self.lock:
            if (worker, epoch) != (self.owner, self.epoch) or now >= self.until or self.result is not None:
                return False
            self.until = now + ttl
            return True

    def commit(self, worker, epoch, now, result):
        with self.lock:
            if (worker, epoch) != (self.owner, self.epoch) or now >= self.until or self.result is not None:
                return False
            self.result = result
            return True

if __name__ == "__main__":
    j = Job()
    a = j.claim("a", 0, 5)
    print(j.heartbeat("a", a, 3, 5))
    b = j.claim("b", 8, 5)
    print(j.commit("a", a, 9, "stale"), j.commit("b", b, 9, "done"))
