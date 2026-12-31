import pytest

def test_audit_checkpoint():
    from audit_checkpoint_demo import chain, verify
    rows = chain("A",["p","a","paid"])
    anchor = ("A",3,rows[-1][2])
    assert verify("A",rows,anchor)
    assert not verify("A",rows[:-1],anchor)
    assert not verify("B",rows,anchor)
    assert not verify("A",chain("A",["p","changed","paid"]),anchor)
    assert verify("A",chain("A",["p","a","paid","read"]),anchor)


def test_deletion_ledger():
    from tenant_deletion_demo import deletion_status, restore
    required = ["rows","cache","backup"]
    assert deletion_status(required,{"rows":"removed"})[0] == "open"
    assert deletion_status(required,{"rows":"removed","cache":"removed","backup":"retained"})[0] == "retained"
    assert deletion_status(required,{s:"removed" for s in required})[0] == "verified"
    assert restore([{"tenant":"A"},{"tenant":"B"}],{"A"}) == [{"tenant":"B"}]
