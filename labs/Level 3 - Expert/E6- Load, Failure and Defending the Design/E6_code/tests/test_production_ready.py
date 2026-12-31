import pytest

def test_slo_burn():
    from slo_burn_demo import burn, alert
    assert burn(20,1000,0.999) == pytest.approx(20)
    assert alert((20,1000),(100,5000)) == "page"
    assert alert((0,1000),(100,5000)) == "normal"
    assert alert((1,10),(100,5000)) == "insufficient"
    with pytest.raises(ValueError):
        alert((11,10),(100,5000))


def test_recovery_drain():
    from recovery_drain_demo import drain_plan
    assert drain_plan(300,120,90,0,10) == {"rate":30,"minutes":10,"decision":"drain"}
    assert drain_plan(300,120,90,10,10)["decision"] == "escalate"
    assert drain_plan(300,90,90,0,10)["minutes"] is None
    assert drain_plan(0,0,0,0,0)["decision"] == "complete"
    with pytest.raises(ValueError):
        drain_plan(-1,10,1,1,1)
