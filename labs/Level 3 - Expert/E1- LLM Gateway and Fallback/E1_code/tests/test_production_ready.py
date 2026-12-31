import pytest

def test_bulkhead_isolation():
    from gateway_bulkhead_demo import Bulkheads, Saturated
    b = Bulkheads({"primary":1,"fallback":1})
    with b.slot("primary"):
        with pytest.raises(Saturated):
            with b.slot("primary"):
                pass
        with b.slot("fallback"):
            pass

def test_bulkhead_release_on_failure():
    from gateway_bulkhead_demo import Bulkheads
    b = Bulkheads({"primary":1})
    with pytest.raises(RuntimeError):
        with b.slot("primary"):
            raise RuntimeError("mock failure")
    with b.slot("primary"):
        pass


def test_reconciliation_replay():
    from spend_reconciliation_demo import Ledger
    l = Ledger(100)
    assert l.reserve("r1",80) and not l.reserve("r2",30)
    assert l.settle("r1","s1",50) == "settled"
    assert l.settle("r1","s1",50) == "replay"
    assert l.reserve("r2",30) and sum(l.rows.values()) == 80
    with pytest.raises(ValueError):
        l.settle("r1","s1",51)
    with pytest.raises(ValueError):
        l.settle("r1","s2",50)

def test_reconciliation_overage():
    from spend_reconciliation_demo import Ledger
    l = Ledger(100)
    assert l.reserve("r",90)
    l.settle("r","s",120)
    assert not l.reserve("next",1)
    assert l.rows["r"] == 120
