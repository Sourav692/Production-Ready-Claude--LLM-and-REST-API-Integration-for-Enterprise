import pytest

def test_identity_mapping():
    from identity_mapping_demo import Mapping, resolve
    a = Mapping("A","CRM","42","x",2,10)
    b = Mapping("B","CRM","42","y",2,10)
    assert resolve([a,b],"A","CRM","42",2,1) == "x"
    for rows,version,now in [([a,a],2,1),([a],1,1),([a],2,10)]:
        with pytest.raises(ValueError):
            resolve(rows,"A","CRM","42",version,now)


def test_completeness():
    from completeness_demo import combine
    result = combine(["CRM","ERP"],{"CRM":("ok",["x"]),"ERP":("denied",["private"])})
    assert not result["complete"] and "ERP" not in result["facts"]
    assert combine(["ERP"],{"ERP":("empty",[])})["complete"]
    assert not combine(["ERP"],{})["complete"]
