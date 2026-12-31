import pytest

def test_breaker_probe():
    from circuit_breaker_demo import Breaker
    b = Breaker()
    old = b.admit(0)
    b.complete(old, False, 0)
    b.complete(old, False, 1)
    b.complete(old, True, 2)
    assert b.state == "open" and b.admit(5) is None
    probe = b.admit(6)
    assert probe is not None and b.admit(6) is None
    b.complete(probe, True, 6)
    assert b.state == "closed"

def test_breaker_failed_probe():
    from circuit_breaker_demo import Breaker
    b = Breaker(threshold=1)
    b.complete(b.admit(0), False, 0)
    b.complete(b.admit(5), False, 5)
    assert b.admit(9) is None


def test_quota_rejected_request_is_not_debited():
    from quota_admission_demo import Quota
    q = Quota(2, 10)
    assert [q.admit(0, n) for n in (6, 5, 4)] == ["admitted", "wait", "admitted"]
    assert q.admit(1, 1) == "wait" and q.admit(60, 10) == "admitted"

def test_quota_concurrent():
    from quota_admission_demo import Quota
    from concurrent.futures import ThreadPoolExecutor
    q = Quota(8, 5)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: q.admit(0, 1), range(20)))
    assert results.count("admitted") == 5
