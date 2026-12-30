"""Read the spans in TRACE_DIR (default: traces).

python show_trace.py                   the newest traces, one line each
python show_trace.py evt_ticket_701    one trace as a tree. Any ID in a span works: event, order, request, trace"""
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class Span:
    trace: str
    id: str
    parent: str | None
    name: str
    service: str
    start: float
    end: float
    failed: bool
    facts: dict = field(default_factory=dict)


def seconds(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


def load(folder: str | Path) -> list[Span]:
    """All finished spans of all programs, oldest first."""
    spans = []
    for path in Path(folder).glob("*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                raw = json.loads(line)
            except ValueError:
                continue  # a program died while it wrote its last line
            spans.append(Span(raw["context"]["trace_id"][2:], raw["context"]["span_id"][2:],
                              raw["parent_id"] and raw["parent_id"][2:], raw["name"],
                              raw["resource"]["attributes"]["service.name"], seconds(raw["start_time"]),
                              seconds(raw["end_time"]), raw["status"]["status_code"] == "ERROR", raw["attributes"]))
    return sorted(spans, key=lambda s: s.start)


SHOWN = {"resolvedesk.tenant": "shop", "error.type": "error", "http.response.status_code": "status",
         "http.request.resend_count": "repeat",
         "resolvedesk.attempt": "attempt", "resolvedesk.status": "job", "resolvedesk.stop": "stop",
         "anthropic.message.stop_reason": "stop", "gen_ai.prompt.version": "prompt", "resolvedesk.release": "release", "resolvedesk.model": "model",
         "resolvedesk.fallback": "instead_of", "gen_ai.usage.input_tokens": "in",
         "gen_ai.usage.output_tokens": "out", "resolvedesk.cost_usd": "cost", "resolvedesk.order_id": "order",
         "resolvedesk.amount_inr": "inr", "anthropic.request.id": "request"}


def facts(span: Span) -> str:
    found = []
    for name, short in SHOWN.items():
        value = span.facts.get(name)
        if value is not None:
            found.append(f"{short}=${value:.6f}" if short == "cost" else f"{short}={value}")
    return " ".join(found)


def summary(spans: list[Span]) -> str:
    """Our own span around each call has the cost. A call without an answer has none, so the sum is "or more"."""
    calls = [s for s in spans if "gen_ai.prompt.version" in s.facts]
    costs = [s.facts.get("resolvedesk.cost_usd") for s in calls]
    known = f"${sum(c for c in costs if c is not None):.6f}" + (" or more" if None in costs else "")
    return (f"{max(s.end for s in spans) - spans[0].start:.1f} s, {len(spans)} spans, {len(calls)} calls to Claude, "
            f"{known}, {sum(s.failed for s in spans)} failed")


def tree(spans: list[Span]) -> list[str]:
    """One line for each span, below its parent. A span whose parent is missing stays visible."""
    ids, zero, lines = {s.id for s in spans}, spans[0].start, []

    def show(span: Span, depth: int) -> None:
        lost = "(parent missing) " if span.parent and span.parent not in ids else ""
        lines.append(f"{span.start - zero:7.2f} {span.end - span.start:7.2f}  {'!' if span.failed else ' '} "
                     f"{'  ' * depth}{lost}{span.name}  [{span.service}] {facts(span)}".rstrip())
        for child in spans:
            if child.parent == span.id:
                show(child, depth + 1)

    for span in spans:
        if span.parent not in ids:
            show(span, 0)
    return lines


def main(args: list[str]) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    everything = load(os.getenv("TRACE_DIR", "traces"))
    traces = {}
    for span in everything:
        traces.setdefault(span.trace, []).append(span)
    if not args:
        for spans in list(traces.values())[-20:]:
            print(f"{spans[0].trace[:8]}  {spans[0].name:<40} {summary(spans)}")
        return
    wanted = [spans for trace, spans in traces.items()
              if trace.startswith(args[0]) or any(args[0] in s.facts.values() for s in spans)]
    if not wanted:
        sys.exit(f"No trace with {args[0]}")
    for spans in wanted:
        print(f"trace {spans[0].trace}: {summary(spans)}\n  start seconds")
        print("\n".join(tree(spans)) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
