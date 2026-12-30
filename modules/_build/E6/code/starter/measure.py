"""What did our tickets cost, how long did they take, and how many failed? Read from the traces.

python measure.py            all tickets in TRACE_DIR (default: traces)

The last line gives the numbers that capacity.py needs."""
import math
import os
import sys
from dataclasses import dataclass

import show_trace


# [percentile]
def percentile(values: list[float], share: float) -> float:
    """The value that `share` of all values do not exceed. 0.95 gives p95."""
    return sum(values) / len(values)  # TODO step 2: this is the average. Sort the values and take the one at the right place


def enough(count: int, share: float) -> bool:
    """p99 of 20 values is only the largest one. We want at least one value above the line."""
    return count * (1 - share) >= 1 - 1e-9
# [/percentile]


def line(name: str, values: list[float], unit: str = "s") -> str:
    parts = [f"p{share * 100:.0f} {percentile(values, share):7.2f} {unit}" if enough(len(values), share)
             else f"p{share * 100:.0f} too few" for share in (0.5, 0.95, 0.99)]
    return f"{name:<14}{'   '.join(parts)}"


# [ticket]
@dataclass
class Ticket:
    seconds: float  # from the webhook to the end of the last attempt, with all pauses
    status: str | None  # done, dead, or queued if it is still waiting
    dollars: float
    calls: int
    uncached: int  # input tokens that count for the rate limit
    output: int
    claude_seconds: float


def ticket_of(spans: list[show_trace.Span]) -> Ticket | None:
    """One trace. None if it is not about a ticket."""
    work = [s for s in spans if s.name == "process ticket"]
    if not work:
        return None
    last = work[0]  # TODO step 2: a ticket can have several attempts. Take the one that ended last
    ours = [s for s in spans if "gen_ai.prompt.version" in s.facts]  # our span around each call: has the cost
    sdk = [s for s in spans if "gen_ai.usage.input_tokens" in s.facts]  # the span of the SDK: has the tokens
    cached = 0  # TODO step 2: the sum of "gen_ai.usage.cache_read.input_tokens" of all spans in sdk. It can be missing
    return Ticket(last.end - min(s.start for s in spans), last.facts.get("resolvedesk.status"),
                  sum(s.facts.get("resolvedesk.cost_usd", 0) for s in ours), len(ours),
                  sum(s.facts["gen_ai.usage.input_tokens"] for s in sdk) - cached,
                  sum(s.facts.get("gen_ai.usage.output_tokens", 0) for s in sdk), sum(s.end - s.start for s in ours))
# [/ticket]


# [report]
def report(tickets: list[Ticket]) -> list[str]:
    ended = tickets  # TODO step 2: only the tickets with the status "done" or "dead"
    if not ended:
        return ["no finished tickets"]
    dead, count = sum(t.status == "dead" for t in ended), len(ended)
    dollars = sum(t.dollars for t in tickets)  # dead tickets cost money too
    done = count - dead
    calls = sum(t.calls for t in ended) or 1
    return [f"tickets       {count} ended, {len(tickets) - count} not yet, {dead} dead: error rate {dead / count:.1%}",
            line("time", [t.seconds for t in ended]),
            f"cost          ${dollars:.4f} in total, " + (f"${dollars / done:.4f} for each solved ticket" if done else "nothing solved"),
            f"for capacity  {calls / count:.1f} calls for each ticket. One call: {sum(t.claude_seconds for t in ended) / calls:.1f} s, "
            f"{sum(t.uncached for t in ended) / calls:.0f} uncached input tokens, {sum(t.output for t in ended) / calls:.0f} output tokens"]
# [/report]


def main() -> None:
    traces = {}
    for span in show_trace.load(os.getenv("TRACE_DIR", "traces")):
        traces.setdefault(span.trace, []).append(span)
    print("\n".join(report([t for spans in traces.values() if (t := ticket_of(spans))])))


if __name__ == "__main__":
    sys.exit(main())
