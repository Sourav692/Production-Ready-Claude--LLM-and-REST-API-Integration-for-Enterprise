import pytest

def test_tool_batch_correlation():
    from tool_batch_demo import Call,Result,dispatch
    def fail():raise RuntimeError("sensitive detail")
    result=dispatch([Call("a","read",{"x":1}),Call("b","fail",{}),Call("c","unknown",{})],
                    {"read":lambda x:str(x),"fail":fail})
    assert result==(Result("a","1"),Result("b","TOOL_FAILED",True),Result("c","INVALID_TOOL",True))
@pytest.mark.parametrize("complete,ids",[(False,["a"]),(True,["a","a"]),(True,[""])])
def test_tool_batch_preflight(complete,ids):
    from tool_batch_demo import Call,dispatch
    calls=[]
    with pytest.raises(ValueError):
        dispatch([Call(i,"read",{}) for i in ids],{"read":lambda:calls.append(1)},complete=complete)
    assert not calls


def test_tool_progress_canonical_and_epoch():
    from tool_progress_demo import ProgressGuard
    g=ProgressGuard()
    assert g.observe("read",{"a":1,"b":2},0)
    assert g.observe("read",{"b":2,"a":1},0)
    assert not g.observe("read",{"a":1,"b":2},0)
    assert g.observe("read",{"a":2},0)
    assert g.observe("read",{"a":1,"b":2},1)
    with pytest.raises(ValueError):g.observe("read",{},0)
def test_tool_progress_separate_tools():
    from tool_progress_demo import ProgressGuard
    g=ProgressGuard(1)
    assert g.observe("order",{"id":"a"},0)
    assert g.observe("ticket",{"id":"a"},0)
    assert not g.observe("order",{"id":"a"},0)
