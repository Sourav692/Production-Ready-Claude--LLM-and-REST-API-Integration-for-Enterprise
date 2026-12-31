"""Offline JWKS rollover with real RSA JWT signatures (PyJWT + cryptography)."""
import time
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER, AUDIENCE = "https://login.example.invalid", "orders-api"
class KeyCache:
    def __init__(self, fetch, ttl=60, cooldown=5):
        self.fetch, self.ttl, self.cooldown = fetch, ttl, cooldown
        self.keys, self.expires, self.last = {}, 0, float("-inf")

    def refresh(self, now):
        self.keys = dict(self.fetch())  # trusted, configured source only
        self.expires, self.last = now + self.ttl, now

    def key(self, kid, now):
        # TODO (Step 9): Refresh only on bounded TTL expiry or an unknown key after cooldown; reject keys that remain unknown.
        raise NotImplementedError("Complete the production lab TODO")

def verify(token, cache, now):
    # TODO (Step 9): Read the unverified header only to select an allowed algorithm and trusted key; verify signature, issuer, audience and required claims.
    raise NotImplementedError("Complete the production lab TODO")

def mint(key, kid, aud=AUDIENCE):
    now = int(time.time())
    return jwt.encode({"iss": ISSUER, "aud": aud, "sub": "customer-1",
                       "iat": now, "exp": now + 120},
                      key, algorithm="RS256", headers={"kid": kid})

def denied(f):
    try:
        f()
    except (jwt.InvalidTokenError, OSError):
        return
    raise AssertionError("accepted invalid token")

if __name__ == "__main__":
    old = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    new = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    served = {"old": old.public_key()}
    cache = KeyCache(lambda: served)
    t0, t1 = mint(old, "old"), mint(new, "new")
    assert verify(t0, cache, 0)["sub"] == "customer-1"
    denied(lambda: verify(t1, cache, 1))
    served["new"] = new.public_key()
    assert verify(t1, cache, 6)["sub"] == "customer-1"
    assert verify(t0, cache, 7)["sub"] == "customer-1"
    denied(lambda: verify(mint(new, "new", "wrong"), cache, 8))
    served.pop("old")
    # Simulate cache expiry after issuer removes the retired key.
    denied(lambda: verify(t0, cache, 67))
    assert verify(t1, cache, 68)["sub"] == "customer-1"
    print("JWKS rotation passed: overlap, new key, wrong audience, retired key")
