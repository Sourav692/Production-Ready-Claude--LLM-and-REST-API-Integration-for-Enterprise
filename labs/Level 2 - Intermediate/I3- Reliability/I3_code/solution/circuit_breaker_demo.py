class Breaker:
    def __init__(self, threshold=2, cooldown=5):
        self.threshold, self.cooldown = threshold, cooldown
        self.state, self.failures, self.generation, self.until = "closed", 0, 0, 0

    def admit(self, now):
        if self.state == "open":
            if now < self.until:
                return None
            self.state = "half-open"
            return self.generation
        if self.state == "half-open":
            return None
        return self.generation

    def complete(self, token, ok, now):
        if token is None or token != self.generation:
            return
        if self.state == "half-open" and ok:
            self.state, self.failures = "closed", 0
            self.generation += 1
        elif self.state == "half-open" or (not ok and self.failures + 1 >= self.threshold):
            self.state, self.until = "open", now + self.cooldown
            self.generation += 1
        elif ok:
            self.failures = 0
        else:
            self.failures += 1

if __name__ == "__main__":
    b = Breaker()
    for now in (0, 1):
        b.complete(b.admit(now), False, now)
    print(b.state, b.admit(2))
    probe = b.admit(6)
    print(b.state, b.admit(6))
    b.complete(probe, True, 6)
    print(b.state)
