import pytest

def test_egress_policy():
    from egress_policy_demo import build_order_url, accept_response
    assert build_order_url("orders","ord_0001") == "https://orders.example.invalid/v1/orders/ord_0001"
    with pytest.raises(PermissionError):
        build_order_url("unknown","ord_0001")
    for value in ("wrong","ord_1","ord_0001/extra",None):
        with pytest.raises(ValueError):
            build_order_url("orders",value)
    with pytest.raises(PermissionError):
        accept_response(302)
    assert accept_response(200) and not accept_response(500)


def test_queued_authorization():
    from queued_authorization_demo import Intent, Worker
    w = Worker()
    job = Intent("A","u","update","t1","op")
    key = ("A","u","update","t1")
    w.grant(key)
    w.revoke(key)
    assert w.execute(job,True) == "denied" and not w.done
    w.grant(key)
    assert w.execute(job,False) == "denied"
    assert w.execute(job,True) == "committed"
    assert w.execute(job,True) == "already done"
    assert w.execute(Intent("B","u","update","t1","op2"),True) == "denied"

def test_queued_authorization_operation_conflict():
    from queued_authorization_demo import Intent, Worker
    w = Worker()
    for r in ("t1","t2"):
        w.grant(("A","u","update",r))
    w.execute(Intent("A","u","update","t1","op"),True)
    with pytest.raises(ValueError):
        w.execute(Intent("A","u","update","t2","op"),True)
