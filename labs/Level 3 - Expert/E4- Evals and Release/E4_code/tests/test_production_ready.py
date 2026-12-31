import pytest

def test_eval_lineage():
    from eval_lineage_demo import split
    rows = [{"id":"a","group":"g1","day":1},{"id":"b","group":"g2","day":5},
            {"id":"c","group":"g3","day":2},{"id":"d","group":"g3","day":6}]
    assert split(rows,5) == {"dev":["a"],"eval":["b"],"quarantine":["c","d"]}
    with pytest.raises(ValueError):
        split(rows+[rows[0]],5)


def test_safety_gate():
    from safety_gate_demo import safety_gate
    rows = [("a","tenant","pass"),("b","tenant","pass"),("c","tenant","pass")]
    assert safety_gate(rows,{"tenant"}) == "pass"
    assert safety_gate(rows,{"tenant","payment"}) == "hold"
    assert safety_gate(rows+[("d","payment","critical")],{"tenant","payment"}) == "block"
    assert safety_gate(rows+[("d","tenant","unknown")],{"tenant"}) == "hold"
    with pytest.raises(ValueError):
        safety_gate(rows+[rows[0]],{"tenant"})
