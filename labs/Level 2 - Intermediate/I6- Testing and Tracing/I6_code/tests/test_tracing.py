"""Step 4: the small tools for spans."""
import json
import os
import re
import subprocess
import sys

import pytest
from opentelemetry.trace import StatusCode

import tracing
from tracing import failed, note, prompt_version, span


def test_span_holds_facts_and_a_time(spans):
    with span("outer", {"a": 1, "nothing": None}):
        with span("inner"):
            note({"b": "two"})
    inner, outer = spans()
    assert dict(outer.attributes) == {"a": 1} and dict(inner.attributes) == {"b": "two"}
    assert inner.parent.span_id == outer.context.span_id and outer.parent is None
    assert outer.start_time <= inner.start_time <= inner.end_time <= outer.end_time


def test_span_an_error_leaves_its_kind_and_not_its_words(spans):
    with pytest.raises(ValueError):
        with span("work"):
            raise ValueError("asha@example.com was charged twice")
    [work] = spans()
    assert work.status.status_code is StatusCode.ERROR and work.attributes["error.type"] == "ValueError"
    assert "asha" not in work.to_json()


def test_failed_marks_the_span_without_an_exception(spans):
    with span("work"):
        failed("503")
    [work] = spans()
    assert work.status.status_code is StatusCode.ERROR and work.attributes["error.type"] == "503"


def test_prompt_version_changes_with_each_part():
    tool = {"name": "get_order", "description": "Look up an order."}
    versions = [prompt_version("Be kind."), prompt_version("Be kind"), prompt_version("Be kind.", [tool]),
                prompt_version("Be kind.", [tool | {"description": "Look up one order."}]),
                prompt_version("Be kind.", None, {"type": "json_schema"})]
    assert len(set(versions)) == 5
    assert all(re.fullmatch("[0-9a-f]{12}", version) for version in versions)
    assert prompt_version("Be kind.", [dict(tool)]) == versions[2]


def test_prompt_version_keeps_the_text(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACE_DIR", str(tmp_path))
    version = prompt_version("Sei freundlich zu Jürgen.", [{"name": "get_order"}])
    kept = json.loads((tmp_path / "prompts" / f"{version}.json").read_text(encoding="utf-8"))
    assert kept == {"system": "Sei freundlich zu Jürgen.", "tools": [{"name": "get_order"}], "output": None}


PROGRAM = """
from tracing import span, start_tracing
start_tracing("demo")
with span("first"):
    with span("second"):
        pass
"""


def run_program(folder, **env):
    subprocess.run([sys.executable, "-c", PROGRAM], check=True, cwd=folder, timeout=30,
                   env={**os.environ, "PYTHONPATH": os.path.dirname(tracing.__file__), **env})


def test_start_tracing_writes_one_line_for_each_span(tmp_path):
    run_program(tmp_path, TRACE_DIR="traces")
    [file] = (tmp_path / "traces").glob("demo-*.jsonl")
    found = [json.loads(line) for line in file.read_text().splitlines()]
    assert [s["name"] for s in found] == ["second", "first"]
    assert found[0]["resource"]["attributes"]["service.name"] == "demo"


def test_start_tracing_without_a_folder_does_nothing(tmp_path):
    run_program(tmp_path)
    assert list(tmp_path.iterdir()) == []
