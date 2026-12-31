from threading import Lock

class Quota:
    def __init__(self, requests, tokens, window=60):
        self.requests, self.tokens, self.window = requests, tokens, window
        self.epoch = -1
        self.used_requests = self.used_tokens = 0
        self.lock = Lock()

    def admit(self, now, tokens):
        # TODO: Validate then atomically reset windows and reserve both limits.
        raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    q = Quota(2, 10)
    print(q.admit(0, 6), q.admit(1, 5), q.admit(2, 4))
    print(q.admit(60, 10))
