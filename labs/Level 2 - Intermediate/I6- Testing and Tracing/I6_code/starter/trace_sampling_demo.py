from hashlib import sha256
from collections import Counter

class Telemetry:
    def __init__(self, percent=10, capacity=10):
        self.percent, self.capacity = percent, capacity
        self.metrics, self.traces = Counter(), []

    def record(self, trace_id, ok, duration_ms, **private):
        # TODO: Count all outcomes, sample safely, allowlist trace fields, count capacity drops.
        raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    t = Telemetry(percent=0, capacity=1)
    t.record("a", True, 10, prompt="private")
    t.record("b", False, 20, token="secret")
    t.record("c", False, 30)
    print(dict(t.metrics))
    print(t.traces)
