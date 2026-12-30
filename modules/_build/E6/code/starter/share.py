"""One shop must not take all places. Challenge of E3."""
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager

from reliability import Full

MOST = 20  # requests of one shop at the same time, at work or waiting. app.py has 40 places


# [share]
class Share:
    def __init__(self, most: int = MOST):
        self.most, self.inside = most, Counter()

    @contextmanager
    def __call__(self, shop: str) -> Iterator[None]:
        if self.inside[shop] >= self.most:
            raise Full  # only this shop hears "busy"
        self.inside[shop] += 1
        try:
            yield
        finally:
            self.inside[shop] -= 1
# [/share]
