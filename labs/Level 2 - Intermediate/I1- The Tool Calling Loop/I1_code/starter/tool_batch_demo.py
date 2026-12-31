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
    # TODO: Preflight all IDs and the complete flag before dispatch. Return exactly one result per valid ID; normalize unknown tools and exceptions.
    raise NotImplementedError("Complete the production lab exercise")

if __name__=="__main__":
    calls=[Call("c1","read",{"order":"A"}),Call("c2","missing",{})]
    result=dispatch(calls,{"read":lambda order: "order "+order})
    assert result==(Result("c1","order A"),Result("c2","INVALID_TOOL",True))
    print("Tool batch passed: correlated results and safe errors")
