import pytest

def test_idempotency_retention_expired_and_conflict():
    from idempotency_retention_demo import Ledger
    l=Ledger(10)
    assert l.start("a","r",500,"USD",0)=="RESERVED"
    assert l.start("a","r",500,"USD",9)=="PENDING_REVIEW"
    assert l.start("a","r",500,"USD",10)=="RECONCILE_EXPIRED"
    assert l.start("a","r",500,"EUR",11)=="CONFLICT"
    l.confirm("a","r")
    assert l.start("a","r",500,"USD",20)=="REPLAY"
def test_idempotency_retention_owner_and_amount():
    from idempotency_retention_demo import Ledger
    l=Ledger()
    assert l.start("a","r",10,"USD",0)=="RESERVED"
    assert l.start("b","r",10,"USD",0)=="RESERVED"
    with pytest.raises(ValueError):l.start("a","bad",True,"USD",0)


def test_transactional_outbox_atomic():
    import sqlite3
    from transactional_outbox_demo import init,create
    a,b=sqlite3.connect(":memory:"),sqlite3.connect(":memory:")
    init(a,b)
    with pytest.raises(RuntimeError):create(a,"e","draft",True)
    assert a.execute("SELECT COUNT(*) FROM action").fetchone()==(0,)
    assert a.execute("SELECT COUNT(*) FROM outbox").fetchone()==(0,)
    create(a,"e","draft")
    create(a,"e","draft")
    with pytest.raises(ValueError):create(a,"e","changed")
def test_transactional_outbox_lost_ack():
    import sqlite3
    from transactional_outbox_demo import init,create,deliver
    a,b=sqlite3.connect(":memory:"),sqlite3.connect(":memory:")
    init(a,b);create(a,"e","review")
    with pytest.raises(RuntimeError):deliver(a,b,"e",True)
    assert a.execute("SELECT sent FROM outbox").fetchone()==(0,)
    deliver(a,b,"e");deliver(a,b,"e")
    assert b.execute("SELECT COUNT(*) FROM notification").fetchone()==(1,)
    assert a.execute("SELECT sent FROM outbox").fetchone()==(1,)
