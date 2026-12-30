"""Challenge: how long do customers feel an outage after it is over?

python recovery.py --per-second 1 --seconds 12 --outage 600 --within 900"""
import argparse
import math


# [recovery]
def capacity(slots: int, seconds: float, most: float = math.inf) -> float:
    """Tickets for each second. The rate limit allows `most`, however many slots there are."""
    return min(slots / seconds, most)


def catch_up(per_second: float, slots: int, seconds: float, outage: float, most: float = math.inf) -> float | None:
    """Seconds from the end of the outage until the queue is empty. None: never."""
    waiting = per_second * outage
    if not waiting:
        return 0
    spare = capacity(slots, seconds, most) - per_second  # new tickets keep coming while we work off the old ones
    return waiting / spare if spare > 0 else None


def slots_for(per_second: float, seconds: float, outage: float, within: float, most: float = math.inf) -> int | None:
    """The smallest number of slots that empties the queue in time. None: no number is enough."""
    needed = per_second + per_second * outage / within
    if needed > most * (1 + 1e-9):
        return None
    return math.ceil(needed * seconds - 1e-9)  # 24.000000000000004 slots are 24
# [/recovery]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name, words in {"per-second": "new tickets", "seconds": "work for one ticket", "outage": "seconds",
                        "within": "seconds until the queue has to be empty"}.items():
        parser.add_argument(f"--{name}", type=float, required=True, help=words)
    parser.add_argument("--most", type=float, default=math.inf, help="tickets for each second that the rate limit allows")
    a = parser.parse_args()
    print("slots:", slots_for(a.per_second, a.seconds, a.outage, a.within, a.most))
