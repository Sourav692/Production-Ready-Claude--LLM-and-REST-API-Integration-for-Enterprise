"""Step 6: who gets which version, the shadow run, and the way back."""
import json
import re

import pytest

import feedback
import jobs
import release
from prompts import PROMPTS
from release import Release, choose

SHOPS = [f"shop_{i}" for i in range(2000)]
TICKET = {"ticket_id": "ticket_1", "customer_id": "cust_001", "text": "The login page is blank."}


def share(value: Release) -> float:
    return sum(choose(shop, release=value).version == "v2" for shop in SHOPS) / len(SHOPS)


def test_ten_percent_of_many_shops():
    assert 0.08 < share(Release(candidate="v2", percent=10)) < 0.12
    assert share(Release(candidate="v2")) == 0 and share(Release(candidate="v2", percent=100)) == 1


def test_a_shop_stays_in_the_group_when_the_share_grows():
    few, more = ({shop for shop in SHOPS if release.gets_candidate(Release(candidate="v2", percent=p), shop)} for p in (10, 30))
    assert few < more


def test_another_candidate_starts_with_other_shops():
    assert [release.bucket(shop, "v2") for shop in SHOPS] != [release.bucket(shop, "v3") for shop in SHOPS]


def test_the_bucket_is_the_same_on_every_machine():
    assert (release.bucket("demo_shop", "v2"), release.bucket("second_shop", "v2")) == (80, 22)


def test_a_named_shop_gets_the_candidate_at_zero_percent():
    value = Release(candidate="v2", shops=["second_shop"])
    assert [choose(shop, release=value).version for shop in ("demo_shop", "second_shop")] == ["v1", "v2"]


@pytest.mark.parametrize("text, easy", [("Where is my parcel?", True), ("আমার পার্সেল কোথায়?", False), ("Mera paisa wapas karo", False),
                                        ("x" * 301, False)])
def test_easy_tickets_go_to_the_small_model(text, easy):
    assert release.is_easy(text) is easy
    assert choose("demo_shop", text, Release(stable="v2", easy="v3")).version == ("v3" if easy else "v2")


def test_no_easy_version_no_routing():
    assert choose("demo_shop", "Where is my parcel?", Release(stable="v2")).version == "v2"


def test_a_change_of_the_file_works_without_a_restart(released):
    assert choose("demo_shop").version == "v1"  # no file yet
    released(candidate="v2", percent=100)
    assert choose("demo_shop").version == "v2"
    released()
    assert choose("demo_shop").version == "v1"


@pytest.mark.parametrize("text", ["{", '{"stable": "v9"}', '{"candidat": "v2"}', '{"percent": 101}', '{"shops": ["nobody"]}'])
def test_a_damaged_file_keeps_the_last_good_one(released, caplog, text):
    released(stable="v2")
    assert choose("demo_shop").version == "v2"
    released.path.write_text(text)
    assert choose("demo_shop").version == "v2" and "damaged" in caplog.text


def test_a_damaged_file_at_the_start_stops_the_program(released):
    released.path.write_text("{")
    with pytest.raises(ValueError):
        release.read()


def test_rollback():
    before = Release(stable="v1", candidate="v2", percent=50, shops=["demo_shop"])
    assert release.rolled_back(before) == Release(stable="v1")
    assert release.rolled_back(Release(stable="v2", easy="v3", previous="v1")) == Release(stable="v2", previous="v1")
    assert release.rolled_back(Release(stable="v2", previous="v1")) == Release(stable="v1")
    assert release.rolled_back(Release()) == Release()


def command(monkeypatch, *words):
    import argparse
    values = {"command": words[0], "version": words[1] if len(words) > 1 else None, "percent": 10, "shops": []}
    release.main(argparse.Namespace(**values))


def test_only_a_version_that_has_passed_is_released(released, monkeypatch):
    with pytest.raises(SystemExit, match="--version v2"):
        command(monkeypatch, "candidate", "v2")
    release.PASSED.write_text(json.dumps({release.key("v2"): {}}))
    command(monkeypatch, "candidate", "v2")
    command(monkeypatch, "promote")
    assert release.read() == Release(stable="v2", previous="v1")
    with pytest.raises(SystemExit, match="--version v2 --easy v3"):  # each pair has an eval of its own
        command(monkeypatch, "easy", "v3")
    command(monkeypatch, "rollback")
    assert release.read() == Release()
    history = [json.loads(line) for line in released.path.with_suffix(".log").read_text().splitlines()]
    assert [line["stable"] for line in history] == ["v1", "v2", "v1"] and all(line["who"] and line["at"] for line in history)


def test_rollback_asks_for_no_eval(released, monkeypatch):
    released(stable="v2", candidate="v3", percent=50)
    command(monkeypatch, "rollback")
    assert release.read().candidate is None


@pytest.fixture
def desk(refunds, jobs_db, mock, monkeypatch):
    """Work on one ticket with a gateway, as the real worker does. Gives the result and what the shop has paid."""
    import asyncio

    import httpx
    from anthropic import AsyncAnthropic

    import gateway
    import spend
    import tenants
    import worker
    from crm_client import CRMClient
    from token_client import orders_http

    def run(ticket=TICKET, event="evt_1", tenant=tenants.TENANTS["demo_shop"]):
        async def go(money):
            async with AsyncAnthropic(max_retries=0) as client, orders_http(refunds[1]) as http, httpx.AsyncClient() as out:
                gate = gateway.Gateway(client, out, money, tenant)
                await worker.work_on(worker.Tools(gate, CRMClient(http), out, jobs_db), jobs.claim(jobs_db, 60))
        jobs.accept_once(jobs_db, event, "ticket", ticket)
        with spend.connect(":memory:") as money:
            asyncio.run(go(money))
            paid = dict(money.execute("SELECT tenant, count(*) FROM spend GROUP BY tenant").fetchall())
        row = jobs_db.execute("SELECT status, outcome FROM jobs WHERE event_id = ?", (event,)).fetchone()
        return row["status"], json.loads(row["outcome"] or "null"), paid
    return run


def kept(db) -> list[tuple]:
    db.execute(feedback.SCHEMA)
    return [tuple(row) for row in db.execute("SELECT shadow, version, fingerprint FROM labels ORDER BY shadow")]


def test_the_worker_uses_the_version_of_the_shop(released, desk, jobs_db):
    released(candidate="v2", shops=["demo_shop"])
    assert desk()[0] == "done"
    assert kept(jobs_db) == [(0, "v2", PROMPTS[("triage", "v2")].fingerprint)]


def test_the_shadow_answers_and_nobody_sees_it(released, desk, jobs_db):
    released(candidate="v2", shadow=True)
    status, result, paid = desk()
    assert status == "done" and [row[:2] for row in kept(jobs_db)] == [(0, "v1"), (1, "v2")]
    assert paid == {"demo_shop": 1, "demo_shop:shadow": 1}


def test_a_broken_shadow_does_not_hurt_the_ticket(released, desk, jobs_db, mock, caplog):
    released(candidate="v2", shadow=True)
    mock.next = ["", "400"]
    status, result, paid = desk()
    assert status == "done" and result["triage"]["category"] and [row[0] for row in kept(jobs_db)] == [0]
    assert re.fullmatch(r"shadow failed id=evt_1 cause=\w+", caplog.records[-1].getMessage())  # the type, never the text


def test_no_shadow_for_a_candidate_with_customers(released, desk, jobs_db, mock):
    released(candidate="v2", shops=["demo_shop"])
    desk()
    assert len(mock.seen) == 1


def test_the_app_uses_the_version_of_the_shop(released, shops, mock):
    released(candidate="v2", shops=["second_shop"])
    for shop, new in (("demo_shop", False), ("second_shop", True)):
        mock.seen.clear()
        answer = shops.web.post("/v1/triage", json={"text": "The page is blank."}, headers={"Authorization": f"Bearer {shops.keys[shop]}"})
        assert answer.status_code == 200 and ("all languages" in str(mock.seen[0]["system"])) is new


def labels(**change):
    from triage import Triage
    return Triage(**{"category": "other", "priority": 3, "order_id": None, "summary": "Asha wants help.", "needs_human": False} | change)


def test_corrections_are_counted_for_each_version(jobs_db):
    v1, v2 = PROMPTS[("triage", "v1")], PROMPTS[("triage", "v2")]
    feedback.keep(jobs_db, "a", v1, labels())
    feedback.keep(jobs_db, "a", v2, labels(needs_human=True), shadow=True)
    feedback.keep(jobs_db, "b", v1, labels())
    assert feedback.counts()[("v2", True)]["differs"] == 1
    feedback.correct(jobs_db, "a", {"needs_human": True, "priority": 2})
    live, shadow = feedback.counts()[("v1", False)], feedback.counts()[("v2", True)]
    assert (live["tickets"], live["wrong"], live["missed"]) == (2, 1, 1) and (shadow["wrong"], shadow["missed"]) == (1, 0)


def test_a_correction_must_be_a_real_label(jobs_db):
    feedback.keep(jobs_db, "a", PROMPTS[("triage", "v1")], labels())
    with pytest.raises(ValueError):
        feedback.correct(jobs_db, "a", {"category": "biling"})
    with pytest.raises(SystemExit):
        feedback.correct(jobs_db, "a", {"summary": "x"})


def test_a_corrected_ticket_becomes_a_test_ticket_without_personal_data(jobs_db):
    jobs.accept_once(jobs_db, "a", "ticket", TICKET | {"text": "Write to asha@example.com, the lamp is hot."})
    feedback.keep(jobs_db, "a", PROMPTS[("triage", "v1")], labels())
    feedback.correct(jobs_db, "a", {"priority": 3})  # somebody has said that it is right
    assert feedback.export(jobs_db) == []
    feedback.correct(jobs_db, "a", {"priority": 1, "needs_human": True})
    [line] = feedback.export(jobs_db)
    assert "asha" not in json.dumps(line).lower() and "[EMAIL_1]" in line["text"]
    assert (line["priority"], line["needs_human"], line["source"]) == (1, True, "mistake")


def test_the_labels_table_holds_no_words_of_the_customer(jobs_db):
    feedback.keep(jobs_db, "a", PROMPTS[("triage", "v1")], labels())
    assert "Asha" not in str([tuple(row) for row in jobs_db.execute("SELECT * FROM labels")])


def test_a_guard_rollback_reaches_the_next_ticket(released):
    released(candidate="v2", percent=100)
    release.write(release.rolled_back(release.read()))
    assert choose("demo_shop").version == "v1"


def test_the_rehearsal_shows_live_and_shadow(released, tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path
    released(candidate="v2", shadow=True)
    done = subprocess.run([sys.executable, str(Path(release.__file__).with_name("rehearse.py"))], capture_output=True, text=True,
                          env=os.environ | {"JOBS_DB": str(tmp_path / "rehearsal.db")}, cwd=tmp_path, timeout=60)
    lines = [line.split() for line in done.stdout.splitlines()]
    assert [line[0] for line in lines] == ["triage@v1", "triage@v2"] and lines[1][1:4] == ["shadow", "tickets", "120"]
