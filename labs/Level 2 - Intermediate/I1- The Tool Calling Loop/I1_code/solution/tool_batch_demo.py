"""Offline tool-call protocol simulation; handlers are local approved reads."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Call:
    id: str
    name: str
    args: dict

@dataclass(frozen=True)
class Result:
    id: str
    content: str
    is_error: bool = False

def dispatch(calls, registry, *, complete=True):
    ids=[c.id for c in calls]
    if not complete or any(not isinstance(i,str) or not i for i in ids) or len(set(ids))!=len(ids):
        raise ValueError("ambiguous or incomplete batch")
    results=[]
    for c in calls:
        if c.name not in registry or not isinstance(c.args,dict):
            results.append(Result(c.id,"INVALID_TOOL",True))
            continue
        try:
            value=registry[c.name](**c.args)
            results.append(Result(c.id,value))
        except Exception:
            results.append(Result(c.id,"TOOL_FAILED",True))
    return tuple(results)

if __name__=="__main__":
    calls=[Call("c1","read",{"order":"A"}),Call("c2","missing",{})]
    result=dispatch(calls,{"read":lambda order: "order "+order})
    assert result==(Result("c1","order A"),Result("c2","INVALID_TOOL",True))
    print("Tool batch passed: correlated results and safe errors")
