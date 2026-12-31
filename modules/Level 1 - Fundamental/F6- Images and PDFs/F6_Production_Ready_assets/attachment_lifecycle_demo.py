"""Local attachment lifecycle. Fake bytes and trusted-worker verdict only."""
from dataclasses import dataclass
from hashlib import sha256
from uuid import uuid4

def digest(data):
    return sha256(data).hexdigest()

@dataclass
class Attachment:
    owner: tuple[str,str]
    source_hash: str
    data: bytes
    expires: int
    state: str="QUARANTINED"
    approved_hash: str | None=None

class Store:
    def __init__(self,max_bytes=32,tenant_quota=64):
        self.max_bytes,self.tenant_quota=max_bytes,tenant_quota
        self.items={}

    def usage(self,tenant,except_id=None):
        return sum(len(a.data) for i,a in self.items.items()
                   if a.owner[0]==tenant and i!=except_id)

    def upload(self,owner,data,expires):
        if not isinstance(data,bytes) or not 0<len(data)<=self.max_bytes:
            raise ValueError("size or bytes invalid")
        if self.usage(owner[0])+len(data)>self.tenant_quota:
            raise ValueError("tenant quota")
        key=uuid4().hex
        self.items[key]=Attachment(owner,digest(data),data,expires)
        return key

    def approve(self,key,source_hash,cleaned,passed,now):
        # Only a trusted worker may call this method, not a model or user.
        a=self.items[key]
        if a.state!="QUARANTINED" or now>=a.expires:
            raise ValueError("invalid transition")
        if digest(a.data)!=a.source_hash or a.source_hash!=source_hash:
            raise ValueError("source integrity mismatch")
        if not passed:
            a.state="REJECTED"
            return
        if not isinstance(cleaned,bytes) or not 0<len(cleaned)<=self.max_bytes:
            raise ValueError("derivative size")
        if self.usage(a.owner[0],key)+len(cleaned)>self.tenant_quota:
            raise ValueError("tenant quota")
        a.data,a.approved_hash,a.state=cleaned,digest(cleaned),"READY"

    def read(self,key,owner,now):
        a=self.items.get(key)
        if a is None or a.owner!=owner:
            raise PermissionError("attachment unavailable")
        if a.state!="READY" or now>=a.expires:
            raise PermissionError("attachment unavailable")
        if digest(a.data)!=a.approved_hash:
            raise ValueError("approved bytes changed")
        return a.data

    def purge_expired(self,now):
        for key in list(self.items):
            if now>=self.items[key].expires:
                del self.items[key]

if __name__=="__main__":
    s=Store()
    owner=("A","alice")
    raw=b"mock receipt"
    key=s.upload(owner,raw,100)
    s.approve(key,digest(raw),b"clean receipt",True,10)
    assert s.read(key,owner,11)==b"clean receipt"
    try:
        s.read(key,("B","alice"),11)
    except PermissionError:
        pass
    else:
        raise AssertionError("tenant leak")
    s.purge_expired(100)
    assert key not in s.items
    print("Attachment lifecycle passed: scanned derivative, isolation and expiry")
