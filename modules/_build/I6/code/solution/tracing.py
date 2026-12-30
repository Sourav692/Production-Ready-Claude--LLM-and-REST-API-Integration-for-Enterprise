"""Traces: what happened to one ticket, in all programs that worked on it.

With TRACE_DIR=traces, each program writes its finished spans into a file in that folder. Without it, nothing is
recorded. Read them with show_trace.py."""
import hashlib
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.trace import SpanKind, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

tracer = trace.get_tracer("resolvedesk")
W3C = TraceContextTextMapPropagator()  # reads and writes the header "traceparent"


# [start]
def start_tracing(service: str) -> None:
    """Call it once, when the program starts. In production, this is the only function that changes."""
    folder = os.getenv("TRACE_DIR")
    if not folder:
        return  # every span below then costs almost nothing and goes nowhere
    Path(folder).mkdir(parents=True, exist_ok=True)
    file = open(Path(folder) / f"{service}-{os.getpid()}.jsonl", "a", encoding="utf-8")
    exporter = ConsoleSpanExporter(out=file, formatter=lambda span: span.to_json(indent=None) + "\n")
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
# [/start]


# [span]
def note(facts: dict) -> None:
    """Add facts to the current span: IDs, numbers and names that we chose. Never text from a person or a model."""
    trace.get_current_span().set_attributes({name: value for name, value in facts.items() if value is not None})


def failed(kind: str) -> None:
    """The current span did not work. kind is a class name or a status code, never a message."""
    trace.get_current_span().set_status(StatusCode.ERROR)
    note({"error.type": kind})


@contextmanager
def span(name: str, facts: dict | None = None, kind: SpanKind = SpanKind.INTERNAL,
         parent: str | None = None) -> Iterator[None]:
    """One piece of work. Spans that start inside become its children.
    parent: a traceparent from another program. Without it, the current span is the parent."""
    context = W3C.extract({"traceparent": parent}) if parent else None
    with tracer.start_as_current_span(name, context, kind, record_exception=False, set_status_on_exception=False):
        note(facts or {})
        try:
            yield
        except BaseException as e:
            failed(type(e).__name__)  # the message may quote the customer
            raise
# [/span]


# [carry]
def traceparent() -> str | None:
    """The address of the current span, for another program. None if nothing is recorded."""
    carrier = {}
    W3C.inject(carrier)
    return carrier.get("traceparent")
# [/carry]


# [prompt]
def prompt_version(system: str, tools: list[dict] | None = None, output: dict | None = None) -> str:
    """A name that changes with every change of the prompt. Tool descriptions and output schema are part of it.
    The text is kept once, in TRACE_DIR/prompts, and each span only holds the name."""
    text = json.dumps({"system": system, "tools": tools, "output": output}, ensure_ascii=False, indent=2)
    version = hashlib.sha256(text.encode()).hexdigest()[:12]
    if folder := os.getenv("TRACE_DIR"):
        path = Path(folder) / "prompts" / f"{version}.json"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return version
# [/prompt]
