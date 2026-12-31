import pytest

def test_batch_inbox():
    import sqlite3
    from batch_result_inbox_demo import init, ingest, missing
    db = sqlite3.connect(":memory:")
    init(db)
    expected = {"a","b"}
    assert ingest(db,"batch",expected,"a","succeeded",{"x":1}) == "inserted"
    assert ingest(db,"batch",expected,"a","succeeded",{"x":1}) == "replay"
    with pytest.raises(ValueError):
        ingest(db,"batch",expected,"a","succeeded",{"x":2})
    with pytest.raises(ValueError):
        ingest(db,"batch",expected,"c","succeeded",{})
    assert missing(db,"batch",expected) == ["b"]
    ingest(db,"batch",expected,"b","expired",{})
    assert missing(db,"batch",expected) == []


def test_mcp_invocation():
    from mcp_invocation_demo import ToolServer, Grant
    s = ToolServer()
    g = Grant("A","orders-mcp",1,"get_order",10)
    assert s.invoke(g,"A","get_order","ord_1",0) == "shipped"
    for grant,tenant,now in [(g,"B",0),(g,"A",10),(Grant("A","other",1,"get_order",10),"A",0)]:
        with pytest.raises(PermissionError):
            s.invoke(grant,tenant,"get_order","ord_1",now)
    s.deploy()
    with pytest.raises(PermissionError):
        s.invoke(g,"A","get_order","ord_1",1)
