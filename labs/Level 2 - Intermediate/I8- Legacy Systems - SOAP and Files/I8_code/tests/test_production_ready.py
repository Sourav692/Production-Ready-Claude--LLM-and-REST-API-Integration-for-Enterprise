import pytest

def test_batch_manifest():
    from batch_manifest_demo import Snapshot
    import hashlib
    raw = b"id,amount_minor\nA,100\n"
    m = {"schema":1,"sha256":hashlib.sha256(raw).hexdigest(),"sequence":1,"count":1,"total_minor":100}
    s = Snapshot()
    s.publish(raw,m)
    for altered in [m,{**m,"sequence":2,"count":2},{**m,"sequence":2,"total_minor":99},{**m,"sequence":2,"sha256":"wrong"}]:
        with pytest.raises(ValueError):
            s.publish(raw,altered)
    assert s.sequence == 1 and s.rows == [("A",100)]


def test_soap_binding():
    from soap_binding_demo import balance, example
    raw = example("<b:AmountMinor>0</b:AmountMinor>")
    assert balance(raw,"r1") == 0
    assert balance(example('<b:AmountMinor xsi:nil="true"/>'),"r1") is None
    with pytest.raises(ValueError):
        balance(raw,"r2")
    with pytest.raises(ValueError):
        balance(raw.replace(b"balance:v1",b"balance:v2"),"r1")
