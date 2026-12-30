"""Step 2: a version is text, model, effort and output together, and nobody edits a released one."""
import dataclasses
import json
import logging
from typing import Literal

import pytest
from pydantic import BaseModel

import prompts
from prompts import PROMPTS, Prompt

V1, V3 = PROMPTS[("triage", "v1")], PROMPTS[("triage", "v3")]
TICKET = "ord_0031 was charged twice."


class Other(BaseModel):
    category: Literal["billing", "delivery"]


@pytest.mark.parametrize("change", [{"text": V1.text + "."}, {"model": "claude-opus-5-6"}, {"effort": "low"}, {"output": Other}])
def test_everything_that_can_change_the_answer_changes_the_fingerprint(change):
    assert dataclasses.replace(V1, **change).fingerprint != V1.fingerprint


def test_a_new_name_alone_is_the_same_prompt():
    assert dataclasses.replace(V1, version="v9").fingerprint == V1.fingerprint and len(V1.fingerprint) == 12


def test_text_cannot_move_from_one_part_to_the_next():
    one, two = (Prompt("x", "v1", text, model, "low", Other) for text, model in (("a\nb", "c"), ("a", "b\nc")))
    assert one.fingerprint != two.fingerprint


def test_an_edited_version_is_found(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(prompts, "LOCK", tmp_path / "lock.json")
    assert prompts.main(["lock"]) == 0 and prompts.main(["check"]) == 0
    before = prompts.LOCK.read_text()
    assert prompts.main(["lock"]) == 0 and prompts.LOCK.read_text() == before  # nothing new, nothing lost
    monkeypatch.setitem(PROMPTS, ("triage", "v1"), dataclasses.replace(V1, text=V1.text + " Be quick."))
    assert prompts.main(["check"]) == 1 and "triage@v1" in capsys.readouterr().out
    assert prompts.main(["lock"]) == 1 and prompts.LOCK.read_text() == before  # lock is no way around it


def test_a_version_that_has_disappeared_is_found():
    assert prompts.changed({V1.label: V1.fingerprint, "triage@v0": "123"}) == ["triage@v0"]


def test_the_supplied_lock_file_fits():
    lock = json.loads(prompts.LOCK.read_text(encoding="utf-8"))
    assert lock == {p.label: p.fingerprint for p in PROMPTS.values()}


def test_triage_asks_with_the_whole_version(mock, claude):
    from triage import triage
    claude(lambda c: triage(c, TICKET, V3))
    sent = mock.seen[0]
    assert (sent["model"], sent["output_config"]["effort"]) == ("claude-haiku-5-5", "low")
    assert "all languages" in str(sent["system"])


def test_every_answer_names_its_version(mock, claude, spans, caplog):
    from triage import triage
    caplog.set_level(logging.INFO, "claude")
    claude(lambda c: triage(c, TICKET, V3))
    name = f"triage@v3 {V3.fingerprint}"
    assert f"prompt={name}" in caplog.text and "model=claude-haiku-5-5" in caplog.text
    assert name in [s.attributes.get("resolvedesk.release") for s in spans()]


def test_without_a_prompt_triage_works_as_before(mock, claude):
    from triage import SYSTEM, triage
    labels = claude(lambda c: triage(c, TICKET))
    assert labels.category.value == "billing" and SYSTEM == V1.text and mock.seen[0]["model"] == "claude-sonnet-5-6"


def test_a_model_may_be_named_without_being_a_fallback(mock, through):
    from triage import triage
    through(lambda gate: triage(gate, TICKET, V3))
    mock.down, mock.seen = {"claude-sonnet-5-6"}, []
    through(lambda gate: triage(gate, TICKET, V1))
    assert "claude-haiku-5-5" not in [sent["model"] for sent in mock.seen]
