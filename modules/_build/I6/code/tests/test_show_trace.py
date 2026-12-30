"""The reader: it shows a whole trace, also when a part of it is missing."""
import json

import pytest

import show_trace
from show_trace import Span, load, summary, tree


def line(id, parent=None, name="work", trace="aa11", start=0, end=1, status="UNSET", **facts) -> str:
    return json.dumps({"name": name, "context": {"trace_id": f"0x{trace}", "span_id": f"0x{id}"},
                       "parent_id": parent and f"0x{parent}", "start_time": f"2026-12-28T10:00:{start:09.6f}Z",
                       "end_time": f"2026-12-28T10:00:{end:09.6f}Z", "status": {"status_code": status},
                       "attributes": facts, "resource": {"attributes": {"service.name": "demo"}}})


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACE_DIR", str(tmp_path))
    (tmp_path / "worker-1.jsonl").write_text("\n".join([
        line("03", "02", "call", start=1.5, end=2, status="ERROR", **{"error.type": "529"}),
        line("02", "01", "process", start=1, end=3), line("07", "06", "lost", start=4, end=5), '{"name": "half a li']))
    (tmp_path / "api-1.jsonl").write_text("\n".join([
        line("01", None, "webhook", end=0.5, **{"messaging.message.id": "evt_1"}),
        line("09", None, "other", trace="bb22", start=9, end=10)]))
    return tmp_path


def test_load_reads_all_files_and_skips_a_broken_line(folder):
    assert [s.name for s in load(folder)] == ["webhook", "process", "call", "lost", "other"]


def test_tree_shows_parents_failures_and_gaps(folder):
    lines = tree([s for s in load(folder) if s.trace == "aa11"])
    assert lines == ["   0.00    0.50    webhook  [demo]",
                     "   1.00    2.00      process  [demo]",
                     "   1.50    0.50  !     call  [demo] error=529",
                     "   4.00    1.00    (parent missing) lost  [demo]"]


@pytest.mark.parametrize("wanted", ["evt_1", "aa11"])
def test_main_finds_a_trace_by_any_id(folder, capsys, wanted):
    show_trace.main([wanted])
    out = capsys.readouterr().out
    assert "process" in out and "other" not in out


def test_main_lists_and_complains(folder, capsys):
    show_trace.main([])
    assert len(capsys.readouterr().out.splitlines()) == 2
    with pytest.raises(SystemExit):
        show_trace.main(["evt_404"])


def test_summary_counts_a_call_once():
    def one(name, **facts):
        return Span("t", name, None, name, "demo", 0, 1, False, facts)
    ask = {"gen_ai.prompt.version": "abc", "resolvedesk.cost_usd": 0.002}
    sdk = {"gen_ai.usage.input_tokens": 100, "gen_ai.usage.output_tokens": 20}
    assert "1 calls to Claude, $0.002000, 0 failed" in summary([one("ask", **ask), one("sdk", **sdk)])
    assert "2 calls to Claude, $0.002000 or more," in summary([one("ask", **ask), one("b", **{"gen_ai.prompt.version": "abc"})])
