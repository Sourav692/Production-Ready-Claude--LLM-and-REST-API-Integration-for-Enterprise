class Breaker:
    def __init__(self, threshold=2, cooldown=5):
        self.threshold, self.cooldown = threshold, cooldown
        self.state, self.failures, self.generation, self.until = "closed", 0, 0, 0

    def admit(self, now):
        # TODO: Enforce cooldown and exclusive probe.
        raise NotImplementedError("Complete the production lab exercise")

    def complete(self, token, ok, now):
        # TODO: Ignore stale tokens and apply state transitions.
        raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    b = Breaker()
    for now in (0, 1):
        b.complete(b.admit(now), False, now)
    print(b.state, b.admit(2))
    probe = b.admit(6)
    print(b.state, b.admit(6))
    b.complete(probe, True, 6)
    print(b.state)
