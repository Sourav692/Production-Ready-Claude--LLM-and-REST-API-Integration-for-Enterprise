"""Challenge: how long do customers feel an outage after it is over?

python recovery.py --per-second 1 --seconds 12 --outage 600 --within 900"""
import argparse
import math


# [recovery]
def capacity(slots: int, seconds: float, most: float = math.inf) -> float:
    """Tickets for each second. The rate limit allows `most`, however many slots there are."""
    return ...  # TODO challenge


def catch_up(per_second: float, slots: int, seconds: float, outage: float, most: float = math.inf) -> float | None:
    """Seconds from the end of the outage until the queue is empty. None: never."""
    return ...  # TODO challenge


def slots_for(per_second: float, seconds: float, outage: float, within: float, most: float = math.inf) -> int | None:
    """The smallest number of slots that empties the queue in time. None: no number is enough."""
    return ...  # TODO challenge
# [/recovery]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name, words in {"per-second": "new tickets", "seconds": "work for one ticket", "outage": "seconds",
                        "within": "seconds until the queue has to be empty"}.items():
        parser.add_argument(f"--{name}", type=float, required=True, help=words)
    parser.add_argument("--most", type=float, default=math.inf, help="tickets for each second that the rate limit allows")
    a = parser.parse_args()
    print("slots:", slots_for(a.per_second, a.seconds, a.outage, a.within, a.most))
