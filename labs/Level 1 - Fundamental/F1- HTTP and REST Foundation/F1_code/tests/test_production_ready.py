import sqlite3
import pytest
from deadline_retry_demo import Reply, call_with_budget
from durable_sync_demo import init, sync_page

@pytest.mark.parametrize("replies,safe,expected", [
    ([Reply(503,2,3),Reply(200,1)],True,("ok",2,6)),
    ([Reply(429,2,10)],True,("deadline",1,2)),
    ([Reply(504,2)],False,("reconcile",1,2)),
    ([Reply(403,1)],True,("stop",1,1)),
    ([Reply(200,9)],True,("deadline",1,8)),
    ([Reply(503,1,0)]*3,True,("attempt_budget",3,3)),
])
def test_retry_policy(replies,safe,expected):
    assert call_with_budget(replies,safe=safe)==expected

def test_jitter_and_attempt_cap():
    disposition, attempts, elapsed = call_with_budget(
        [Reply(503,1),Reply(200,1)],safe=True)
    assert disposition=="ok" and attempts==2 and 2<=elapsed<=2.25
    assert call_with_budget([Reply(503,1)],safe=True,max_attempts=1)==("attempt_budget",1,1)

def test_atomic_checkpoint_rollback_and_restart(tmp_path):
    path=tmp_path/"sync.sqlite"
    rows=[(i,i*100) for i in range(1,7)]
    db=sqlite3.connect(path)
    init(db)
    assert sync_page(db,rows)
    with pytest.raises(RuntimeError,match="simulated"):
        sync_page(db,rows,crash=True)
    assert db.execute("SELECT id FROM orders ORDER BY id").fetchall()==[(1,),(2,)]
    assert db.execute("SELECT cursor FROM checkpoint").fetchone()==(2,)
    db.close()
    with sqlite3.connect(path) as db:
        while sync_page(db,rows):
            pass
        assert db.execute("SELECT id,amount FROM orders ORDER BY id").fetchall()==rows
        assert db.execute("SELECT cursor FROM checkpoint").fetchone()==(6,)
        assert not sync_page(db,rows)
