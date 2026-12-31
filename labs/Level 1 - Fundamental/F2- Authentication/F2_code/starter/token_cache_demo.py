"""Synthetic tokens only; no credentials, external requests or token logs."""
from dataclasses import dataclass
from threading import Lock

@dataclass(frozen=True)
class Key:
    issuer: str
    tenant: str
    client: str
    subject: str
    audience: str
    scopes: tuple[str, ...]

@dataclass(frozen=True)
class Token:
    value: str
    soft: int
    hard: int

class Cache:
    def __init__(self, login):
        self.login, self.entries, self.retry_at, self.lock = login, {}, {}, Lock()

    def get(self, key, now):
        # One lock is deliberately simple; production uses a bounded per-key lock map.
        # TODO (Step 10): Use the identity-scoped cache under the lock; handle soft/hard cutoff, transient failure and cooldown; never reuse revoked or expired tokens.
        raise NotImplementedError("Complete the production lab TODO")

    def invalidate(self, key, rejected):
        # TODO (Step 10): Remove only the exact rejected token generation for this key.
        raise NotImplementedError("Complete the production lab TODO")

if __name__ == "__main__":
    up, attempts = True, []
    def login(k, now):
        attempts.append((k.tenant, now))
        if not up:
            raise OSError("transient outage")
        return Token(f"synthetic-{k.tenant}-{now}", now + 45, now + 55)
    def key(tenant):
        return Key("issuer", tenant, "resolvedesk", "alice", "orders", ("read",))
    cache, a, b = Cache(login), key("A"), key("B")
    a0, b0 = cache.get(a, 0), cache.get(b, 0)
    assert a0 != b0
    assert cache.get(a, 10) == a0
    up = False
    assert cache.get(a, 46) == a0
    assert cache.get(a, 47) == a0
    assert len(attempts) == 3
    try:
        cache.get(a, 55)
    except OSError:
        pass
    else:
        raise AssertionError("unsafe stale token")
    up = True
    a1 = cache.get(a, 58)
    cache.invalidate(a, a0)
    assert cache.get(a, 59) == a1
    cache.invalidate(a, a1)
    assert cache.get(a, 60) != a1
    print("Token cache passed: isolation, cooldown, hard expiry and exact invalidation")
