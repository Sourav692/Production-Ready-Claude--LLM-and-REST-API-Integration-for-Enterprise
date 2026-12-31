from contextlib import contextmanager
from threading import BoundedSemaphore

class Saturated(Exception):
    pass

class Bulkheads:
    def __init__(self, limits):
        self.pools = {name: BoundedSemaphore(n) for name, n in limits.items()}

    @contextmanager
    def slot(self, provider):
        pool = self.pools[provider]
        if not pool.acquire(blocking=False):
            raise Saturated(provider)
        try:
            yield provider
        finally:
            pool.release()

if __name__ == "__main__":
    b = Bulkheads({"primary": 1, "fallback": 1})
    with b.slot("primary"):
        try:
            with b.slot("primary"):
                pass
        except Saturated:
            print("primary saturated")
        with b.slot("fallback"):
            print("fallback available")
    with b.slot("primary"):
        print("primary released")
