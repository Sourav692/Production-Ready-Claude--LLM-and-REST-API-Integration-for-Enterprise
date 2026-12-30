"""One shop must not take all places. Challenge of E3."""
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager

from reliability import Full

MOST = 20  # requests of one shop at the same time, at work or waiting. app.py has 40 places


# [share]
class Share:
    """Challenge: at most `most` places for each shop. This version lets everybody in."""

    def __init__(self, most: int = MOST):
        self.most = most

    @contextmanager
    def __call__(self, shop: str) -> Iterator[None]:
        yield
# [/share]
