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
    # TODO step 5: with a parent, read the context from it: W3C.extract({"traceparent": parent}).
    context = None
    # TODO step 4: by default, the text of an exception gets into the span. Switch off both ways,
    # mark the span as failed with the class name of the exception, and raise it again.
    with tracer.start_as_current_span(name, context, kind):
        note(facts or {})
        yield
# [/span]


# [carry]
def traceparent() -> str | None:
    """The address of the current span, for another program. None if nothing is recorded."""
    # TODO step 5: W3C.inject(carrier) writes the address of the current span into a dict.
    return None
# [/carry]


# [prompt]
def prompt_version(system: str, tools: list[dict] | None = None, output: dict | None = None) -> str:
    """A name that changes with every change of the prompt. Tool descriptions and output schema are part of it.
    The text is kept once, in TRACE_DIR/prompts, and each span only holds the name."""
    # TODO step 4: put the three parts into one JSON text (ensure_ascii=False, indent=2).
    # The version is the start of its SHA-256, 12 characters. Write the text into the file below, if it is new.
    # Path(os.getenv("TRACE_DIR")) / "prompts" / f"{version}.json"
    return "unknown"
# [/prompt]
