from dataclasses import dataclass
from threading import Lock

@dataclass(frozen=True)
class Grant:
    tenant: str
    audience: str
    generation: int
    tool: str
    expires: int

class ToolServer:
    def __init__(self):
        self.generation, self.lock = 1, Lock()
        self.rows = {"A":{"ord_1":"shipped"}, "B":{"ord_1":"pending"}}

    def deploy(self):
        with self.lock:
            self.generation += 1

    def invoke(self, grant, tenant, tool, order, now):
        # TODO: Enforce audience, tenant, tool, expiry and current catalog generation atomically with mock read.
        raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    s = ToolServer()
    g = Grant("A","orders-mcp",1,"get_order",10)
    print(s.invoke(g,"A","get_order","ord_1",0))
    s.deploy()
    try:
        s.invoke(g,"A","get_order","ord_1",1)
    except PermissionError:
        print("stale grant rejected")
