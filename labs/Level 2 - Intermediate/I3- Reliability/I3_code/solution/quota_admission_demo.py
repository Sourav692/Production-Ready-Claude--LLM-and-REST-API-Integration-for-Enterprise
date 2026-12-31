from threading import Lock

class Quota:
    def __init__(self, requests, tokens, window=60):
        self.requests, self.tokens, self.window = requests, tokens, window
        self.epoch = -1
        self.used_requests = self.used_tokens = 0
        self.lock = Lock()

    def admit(self, now, tokens):
        if type(tokens) is not int or tokens <= 0:
            raise ValueError("positive integer estimate required")
        with self.lock:
            epoch = now // self.window
            if epoch < self.epoch:
                raise ValueError("clock moved backward")
            if epoch != self.epoch:
                self.epoch = epoch
                self.used_requests = self.used_tokens = 0
            if tokens > self.tokens:
                return "too_large"
            if self.used_requests >= self.requests or self.used_tokens + tokens > self.tokens:
                return "wait"
            self.used_requests += 1
            self.used_tokens += tokens
            return "admitted"

if __name__ == "__main__":
    q = Quota(2, 10)
    print(q.admit(0, 6), q.admit(1, 5), q.admit(2, 4))
    print(q.admit(60, 10))
