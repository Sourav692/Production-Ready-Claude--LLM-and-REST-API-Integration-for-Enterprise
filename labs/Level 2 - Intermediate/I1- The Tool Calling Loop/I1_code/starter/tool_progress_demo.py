"""In-memory run guard for already validated, read-only tool arguments."""
import hashlib,json

class ProgressGuard:
    def __init__(self,max_same=2):
        if max_same<1:raise ValueError("positive limit required")
        self.limit=max_same
        self.epoch=0
        self.counts={}

    def observe(self,name,args,verified_version):
        # TODO: Check monotonic trusted state version, reset only on verified progress, canonicalize the read intent and enforce the per-epoch repeat cap.
        raise NotImplementedError("Complete the production lab exercise")

if __name__=="__main__":
    g=ProgressGuard()
    assert g.observe("read",{"a":1,"b":2},0)
    assert g.observe("read",{"b":2,"a":1},0)
    assert not g.observe("read",{"a":1,"b":2},0)
    assert g.observe("read",{"a":1,"b":2},1)
    print("Progress guard passed: canonical repeats blocked and trusted progress resets")
