import pytest
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwks_rotation_demo import KeyCache, mint, verify
from token_cache_demo import Key, Token, Cache

def test_jwks_rollover_and_retirement():
    old=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    new=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    served={"old":old.public_key()}
    fetches=[]
    def fetch():
        fetches.append(1)
        return served
    cache=KeyCache(fetch)
    a,b=mint(old,"old"),mint(new,"new")
    assert verify(a,cache,0)["sub"]=="customer-1"
    with pytest.raises(jwt.InvalidTokenError):verify(b,cache,1)
    assert len(fetches)==1
    served["new"]=new.public_key()
    assert verify(b,cache,6)["sub"]=="customer-1"
    assert verify(a,cache,7)["sub"]=="customer-1"
    with pytest.raises(jwt.InvalidTokenError):verify(mint(new,"new","wrong"),cache,8)
    served.pop("old")
    with pytest.raises(jwt.InvalidTokenError):verify(a,cache,67)
    assert verify(b,cache,68)["sub"]=="customer-1"

def test_key_cache_expired_refresh_failure():
    fail=False
    def fetch():
        if fail:raise OSError("offline")
        return {"a":"synthetic-public-key"}
    cache=KeyCache(fetch,ttl=5)
    assert cache.key("a",0)=="synthetic-public-key"
    fail=True
    with pytest.raises(OSError):cache.key("a",5)

def test_token_identity_and_refresh_outage():
    calls=[]
    up=True
    def login(k,now):
        calls.append(k)
        if not up:raise OSError("offline")
        return Token(f"{k.tenant}-{k.scopes}-{now}",now+45,now+55)
    a=Key("issuer","A","client","alice","orders",("read",))
    b=Key("issuer","B","client","alice","orders",("read",))
    c=Key("issuer","A","client","alice","orders",("write",))
    cache=Cache(login)
    a0=cache.get(a,0)
    assert cache.get(b,0)!=a0
    assert cache.get(c,0)!=a0
    assert cache.get(a,10)==a0
    up=False
    assert cache.get(a,46)==a0
    assert cache.get(a,47)==a0 and len(calls)==4
    with pytest.raises(OSError):cache.get(a,55)
    up=True
    a1=cache.get(a,58)
    cache.invalidate(a,a0)
    assert cache.get(a,59)==a1
    cache.invalidate(a,a1)
    assert cache.get(a,60)!=a1

def test_permission_error_never_falls_back():
    bad=False
    def login(k,now):
        if bad:raise PermissionError("revoked")
        return Token("mock",now+45,now+55)
    k=Key("issuer","A","client","alice","orders",("read",))
    cache=Cache(login)
    cache.get(k,0)
    bad=True
    with pytest.raises(PermissionError):cache.get(k,46)
    assert k not in cache.entries
