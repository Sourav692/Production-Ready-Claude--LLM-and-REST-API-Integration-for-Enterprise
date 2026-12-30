"""Answers that we have given a moment ago. The same question again costs nothing and is fast."""
import time
from collections.abc import Callable


# [answers]
class Answers:
    """In the memory of one process. key is a tuple of everything that changes the answer, the shop first."""

    def __init__(self, seconds: float = 30, most: int = 1000, clock: Callable[[], float] = time.monotonic):
        self.seconds, self.most, self.clock = seconds, most, clock
        self.known: dict[tuple, tuple[float, str]] = {}  # key: (when it ends, the answer)

    def get(self, *key) -> str | None:
        ends, answer = self.known.get(key, (0, None))
        return answer if self.clock() < ends else None

    def put(self, answer: str, *key) -> None:
        self.known.pop(key, None)  # so that it moves to the end
        self.known[key] = (self.clock() + self.seconds, answer)
        if len(self.known) > self.most:
            del self.known[next(iter(self.known))]  # the oldest one
# [/answers]
