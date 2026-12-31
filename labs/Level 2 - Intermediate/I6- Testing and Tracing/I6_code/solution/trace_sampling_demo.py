from hashlib import sha256
from collections import Counter

class Telemetry:
    def __init__(self, percent=10, capacity=10):
        self.percent, self.capacity = percent, capacity
        self.metrics, self.traces = Counter(), []

    def record(self, trace_id, ok, duration_ms, **private):
        status = "ok" if ok else "error"
        self.metrics[status] += 1
        bucket = int(sha256(trace_id.encode()).hexdigest(), 16) % 100
        if ok and bucket >= self.percent:
            return
        if len(self.traces) >= self.capacity:
            self.metrics["trace_dropped"] += 1
            return
        self.traces.append({"status": status, "duration_ms": duration_ms})

if __name__ == "__main__":
    t = Telemetry(percent=0, capacity=1)
    t.record("a", True, 10, prompt="private")
    t.record("b", False, 20, token="secret")
    t.record("c", False, 30)
    print(dict(t.metrics))
    print(t.traces)
