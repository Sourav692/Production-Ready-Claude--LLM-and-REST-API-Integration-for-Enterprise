import pytest

def test_context_pack():
    from context_budget_demo import pack
    assert pack(100, 20, 10, [("p",20)],[("old",25),("pair",30),("latest",15)]) == [("p",20),("pair",30),("latest",15)]
    with pytest.raises(ValueError):
        pack(30, 10, 10, [("policy",11)], [])
    with pytest.raises(ValueError):
        pack(40, 10, 10, [("policy",10)],[("latest",11)])


def test_cache_gate():
    from cache_canary_demo import gate
    a = [(str(i),True,10) for i in range(3)]
    assert gate(a, [(str(i),True,6) for i in range(3)]) == "promote"
    assert gate(a, [("0",True,1),("1",False,1),("2",True,1)]) == "hold: quality"
    assert gate(a, [("x",True,1)]) == "hold: cohort"
    assert gate(a, a) == "hold: cost"
