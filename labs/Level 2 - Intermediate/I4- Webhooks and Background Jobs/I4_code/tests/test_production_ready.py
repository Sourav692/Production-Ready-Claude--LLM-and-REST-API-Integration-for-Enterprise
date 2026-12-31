import pytest

def test_lease_stale_commit():
    from lease_fencing_demo import Job
    j = Job()
    a = j.claim("a", 0, 5)
    assert j.heartbeat("a", a, 3, 5)
    assert j.claim("b", 7, 5) is None
    b = j.claim("b", 8, 5)
    assert b > a and not j.heartbeat("a", a, 8, 5)
    assert not j.commit("a", a, 9, "stale")
    assert j.commit("b", b, 9, "done")
    assert not j.commit("b", b, 9, "again")


def test_redrive_decisions():
    from dlq_redrive_demo import DeadLetter, redrive
    assert redrive(DeadLetter("x", 1, "unknown"), True, True, True)["decision"] == "reconcile"
    assert redrive(DeadLetter("x", 1, "transient"), True, True, False)["decision"] == "hold"
    assert redrive(DeadLetter("x", 3, "transient"), True, True, True)["decision"] == "escalate"
    assert redrive(DeadLetter("x", 1, "transient"), True, True, True) == {"decision":"enqueue","operation_id":"x","attempt_id":"x:2"}
