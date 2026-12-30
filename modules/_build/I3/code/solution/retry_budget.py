"""Challenge: stop repeating when almost everything fails."""


class RetryBudget:
    """A retry costs 1. Every first attempt earns a little. So in a long outage, retries add only a tenth to the traffic."""

    def __init__(self, share: float = 0.1, most: float = 10):
        self.share, self.most = share, most
        self.left = most  # full at the start, so that a short problem is repaired as before

    def earn(self) -> None:
        self.left = min(self.most, self.left + self.share)

    def spend(self) -> bool:
        if self.left < 1:
            return False
        self.left -= 1
        return True
