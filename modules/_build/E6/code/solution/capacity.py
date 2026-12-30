"""How much can ResolveDesk carry, and what breaks first? Only arithmetic, no load.

python capacity.py --per-second 5 --seconds 12 --input 4000 --output 500
python capacity.py --per-second 5 --seconds 12 --input 4000 --output 500 --times 10 --cached 0.8 --slots 80

--per-second, --seconds, --input and --output are about one call to Claude. measure.py shows yours."""
import argparse
from dataclasses import dataclass, replace

# Claude Sonnet 5.6: requests, uncached input tokens and output tokens for each minute, for the whole organization.
# https://platform.claude.com/docs/en/api/rate-limits, checked on 30 December 2026. Your own limits are in the Console
LIMITS = {"Start": (4_000, 2_000_000, 400_000), "Build": (10_000, 5_000_000, 1_000_000),
          "Scale": (13_000, 10_000_000, 2_000_000)}
NAMES = ("requests", "input tokens", "output tokens")


# [load]
@dataclass(frozen=True)
class Load:
    per_second: float  # calls to Claude that start each second
    seconds: float  # how long one call takes, on average
    input: int  # tokens for each call, cached ones included
    output: int
    cached: float = 0  # the share of the input that is read from the cache

    @property
    def in_flight(self) -> float:
        """Little's law: calls that are open at the same time, on average."""
        return self.per_second * self.seconds

    def per_minute(self) -> dict[str, float]:
        """What counts for the rate limits. Tokens that are read from the cache do not."""
        calls = self.per_second * 60
        return dict(zip(NAMES, (calls, calls * self.input * (1 - self.cached), calls * self.output)))
# [/load]


# [first]
def used(load: Load, tier: str, slots: int | None = None) -> dict[str, float]:
    """The share of each limit that this load takes. 1.0 is all of it."""
    shares = {name: need / limit for (name, need), limit in zip(load.per_minute().items(), LIMITS[tier])}
    if slots:
        shares["worker slots"] = load.in_flight / slots
    return shares


def first(load: Load, tier: str, slots: int | None = None) -> tuple[str, float]:
    """What breaks first, and how many times today's load that is."""
    name, share = max(used(load, tier, slots).items(), key=lambda item: item[1])
    return name, 1 / share
# [/first]


def main(args: argparse.Namespace) -> None:
    load = Load(args.per_second * args.times, args.seconds, args.input, args.output, args.cached)
    print(f"calls in flight, on average: {load.in_flight:.0f}")
    print(f"{'for each minute':<16}{'needed':>12}" + "".join(f"{tier:>8}" for tier in LIMITS))
    for name, need in load.per_minute().items():
        print(f"{name:<16}{need:>12,.0f}" + "".join(f"{used(load, tier)[name]:>8.0%}" for tier in LIMITS))
    if args.slots:
        print(f"{'worker slots':<16}{load.in_flight:>12,.0f}" + f"{load.in_flight / args.slots:>8.0%} of {args.slots}")
    for tier in LIMITS:
        name, times = first(load, tier, args.slots)
        print(f"{tier}: {name} run out first, at {times:.2f} times this load")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-second", type=float, required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--input", type=int, required=True)
    parser.add_argument("--output", type=int, required=True)
    parser.add_argument("--cached", type=float, default=0, help="0.8 means that 80%% of the input comes from the cache")
    parser.add_argument("--times", type=float, default=1, help="10 means ten times the load")
    parser.add_argument("--slots", type=int, help="worker programs x AT_WORK")
    main(parser.parse_args())
