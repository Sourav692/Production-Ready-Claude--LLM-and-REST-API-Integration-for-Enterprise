"""Steps 5 to 7: what a drill has to prove. The drills themselves run with python drills.py."""
from types import SimpleNamespace as Seen

import pytest

import drills

GOOD = {
    "outage": dict(sent=20, accepted=20, done=20, dead=0, refused=50, patience=720, outage=600),
    "slow": dict(failed_lookups=5, longest_work=15.1, deadline=20, slowest_webhook=0.01, others_waited=10),
    "webhook": dict(sent=100, accepted=100, new=1, jobs=1, refunds=1),
    "crash": dict(paid_at_death=1, noted="approved", attempts=2, status="done", refunds=1),
    "rollback": dict(bad_before=5, decision="rollback: 2 people were missed", bad_after=0, seconds=1.0, tickets_after=5),
}


def broken(name, **change):
    """How many claims are not true?"""
    check = drills.DRILLS[name][1]
    return [bool(ok) for ok in check(Seen(**{**GOOD[name], **change})).values()].count(False)


@pytest.mark.parametrize("name", GOOD)
def test_a_good_run_keeps_every_promise(name):
    claims = drills.DRILLS[name][1](Seen(**GOOD[name]))
    assert claims and all(claims.values())


@pytest.mark.parametrize("name, change", [
    ("outage", {"refused": 0}), ("outage", {"accepted": 19}), ("outage", {"done": 19, "dead": 1}), ("outage", {"patience": 450}),
    ("slow", {"failed_lookups": 0}), ("slow", {"longest_work": 60}), ("slow", {"slowest_webhook": 5}), ("slow", {"others_waited": 45}),
    ("webhook", {"sent": 1, "accepted": 1}), ("webhook", {"accepted": 99}), ("webhook", {"new": 2}), ("webhook", {"jobs": 2}),
    ("webhook", {"refunds": 2}),
    ("crash", {"paid_at_death": 0}), ("crash", {"noted": "paid"}), ("crash", {"attempts": 1}), ("crash", {"status": "running"}),
    ("crash", {"refunds": 2}), ("crash", {"refunds": 0}),
    ("rollback", {"bad_before": 0}), ("rollback", {"decision": "wait: too few"}), ("rollback", {"bad_after": 1}),
    ("rollback", {"seconds": 200.0}), ("rollback", {"tickets_after": 0}),
])
def test_one_thing_wrong_is_noticed(name, change):
    assert broken(name, **change) >= 1


def test_the_report_shows_the_broken_promise():
    seen = Seen(**{**GOOD["outage"], "dead": 1, "done": 19})
    text = drills.report("outage", seen, drills.outage(seen))
    assert text.startswith("outage: BROKEN") and "NO  every ticket is done" in text and "dead=1" in text


def test_an_unknown_drill_starts_nothing():
    with pytest.raises(SystemExit, match="There is no drill fire"):
        drills.main(["fire"])
