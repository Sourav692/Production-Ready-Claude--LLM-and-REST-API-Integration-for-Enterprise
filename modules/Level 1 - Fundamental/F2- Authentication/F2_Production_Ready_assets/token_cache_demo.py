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
        with self.lock:
            old = self.entries.get(key)
            if old and now < old.soft:
                return old
            if now < self.retry_at.get(key, 0):
                if old and now < old.hard:
                    return old
                raise OSError("login unavailable")
            try:
                fresh = self.login(key, now)
            except PermissionError:
                self.entries.pop(key, None)
                raise
            except OSError:  # only transient dependency failure
                self.retry_at[key] = now + 3
                if old and now < old.hard:
                    return old
                raise
            self.entries[key] = fresh
            self.retry_at.pop(key, None)
            return fresh

    def invalidate(self, key, rejected):
        with self.lock:
            if self.entries.get(key) == rejected:
                self.entries.pop(key, None)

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
