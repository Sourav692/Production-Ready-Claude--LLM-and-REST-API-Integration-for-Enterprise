"""In-memory run guard for already validated, read-only tool arguments."""
import hashlib,json

class ProgressGuard:
    def __init__(self,max_same=2):
        if max_same<1:raise ValueError("positive limit required")
        self.limit=max_same
        self.epoch=0
        self.counts={}

    def observe(self,name,args,verified_version):
        if type(verified_version) is not int or verified_version<self.epoch:
            raise ValueError("invalid progress version")
        if verified_version>self.epoch:
            self.counts.clear()
            self.epoch=verified_version
        raw=json.dumps([name,args],sort_keys=True,separators=(",",":"),allow_nan=False)
        key=hashlib.sha256(raw.encode()).hexdigest()
        self.counts[key]=self.counts.get(key,0)+1
        return self.counts[key]<=self.limit

if __name__=="__main__":
    g=ProgressGuard()
    assert g.observe("read",{"a":1,"b":2},0)
    assert g.observe("read",{"b":2,"a":1},0)
    assert not g.observe("read",{"a":1,"b":2},0)
    assert g.observe("read",{"a":1,"b":2},1)
    print("Progress guard passed: canonical repeats blocked and trusted progress resets")
