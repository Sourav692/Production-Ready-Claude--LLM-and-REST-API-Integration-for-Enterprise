"""Which work took the time of a ticket? python where_time_went.py evt_ticket_701"""
import os
import sys

from show_trace import Span, load


def covered(pieces: list[tuple[float, float]]) -> float:
    """How long at least one of the pieces was running."""
    total, until = 0.0, float("-inf")
    for start, end in sorted(pieces):
        total += max(0.0, end - max(start, until))
        until = max(until, end)
    return total


def own_time(span: Span, spans: list[Span]) -> float:
    """The time of a span in which none of its children ran."""
    inside = [(max(s.start, span.start), min(s.end, span.end)) for s in spans if s.parent == span.id]
    return span.end - span.start - covered(inside)


def where(spans: list[Span]) -> list[tuple[str, float]]:
    """(name, seconds) with the largest first. "waiting" is the time in which nothing ran at all."""
    totals = {"waiting": max(s.end for s in spans) - min(s.start for s in spans) - covered([(s.start, s.end) for s in spans])}
    for span in spans:
        totals[span.name] = totals.get(span.name, 0.0) + own_time(span, spans)
    return sorted(totals.items(), key=lambda pair: -pair[1])


if __name__ == "__main__":
    everything = load(os.getenv("TRACE_DIR", "traces"))
    found = {s.trace for s in everything if len(sys.argv) == 2 and sys.argv[1] in s.facts.values()}
    if not found:
        sys.exit(__doc__)
    for trace in found:
        for name, seconds in where([s for s in everything if s.trace == trace]):
            if seconds >= 0.01:
                print(f"{seconds:7.2f} s  {name}")
