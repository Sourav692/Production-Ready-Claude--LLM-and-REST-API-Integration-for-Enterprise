"""Challenge: take a bad candidate back without waiting for a person.

python guard.py    look at the numbers in feedback.py, and roll back if the candidate is worse

A timer, such as cron, starts it every few minutes. It can only go back. Going forward is the decision of a person."""
from collections import Counter

import feedback
import release

FEW = 50  # below this number of tickets, a share says nothing
MISSED = 2  # so many missed people are too many, however few tickets there are
WORSE = 0.05  # the candidate may be wrong this much more often than the stable version


# [decide]
def decide(stable: Counter, candidate: Counter) -> tuple[str, str]:
    """"rollback", "wait" or "fine", and the reason."""
    if candidate["missed"] >= MISSED:
        return "rollback", f"{candidate['missed']} people were missed"
    if min(stable["tickets"], candidate["tickets"]) < FEW:
        return "wait", f"{candidate['tickets']} and {stable['tickets']} tickets are too few"
    old, new = (c["wrong"] / c["tickets"] for c in (stable, candidate))
    if new > old + WORSE:
        return "rollback", f"{new:.0%} corrected, and {old:.0%} with the stable version"
    return "fine", f"{new:.0%} corrected, and {old:.0%} with the stable version"
# [/decide]


def main() -> None:
    now = release.read()
    if not now.candidate or now.shadow:
        return print("nothing to guard")
    counts = feedback.counts()
    what, why = decide(*(counts.get((version, False), Counter()) for version in (now.stable, now.candidate)))
    print(f"{what}: {why}")
    if what == "rollback":
        release.write(release.rolled_back(now))


if __name__ == "__main__":
    main()
