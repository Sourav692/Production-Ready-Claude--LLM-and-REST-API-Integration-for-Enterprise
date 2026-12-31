import pytest

def test_semantic_contract():
    from semantic_contract_demo import validate_order
    p = {"version":"1","unit":"minor","currency":"INR","owner":"c1","amount":12500}
    assert validate_order(p,"c1") == 12500
    for key,value in [("version","2"),("unit","major"),("owner","c2"),("amount",True),("currency","USD")]:
        with pytest.raises(ValueError):
            validate_order({**p,key:value},"c1")


def test_trace_sampling():
    from trace_sampling_demo import Telemetry
    t = Telemetry(percent=0, capacity=1)
    t.record("a",True,1,prompt="secret")
    t.record("b",False,2,token="private")
    t.record("c",False,3)
    assert dict(t.metrics) == {"ok":1,"error":2,"trace_dropped":1}
    assert t.traces == [{"status":"error","duration_ms":2}]
