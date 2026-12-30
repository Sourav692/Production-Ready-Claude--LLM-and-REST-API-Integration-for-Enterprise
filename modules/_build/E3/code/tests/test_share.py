"""The challenge: one shop cannot take all places."""
import asyncio

import pytest

import share
from reliability import Full

if not hasattr(share.Share(), "inside"):
    pytest.skip("share.Share is the challenge", allow_module_level=True)


def test_challenge_only_the_busy_shop_is_refused():
    places = share.Share(2)
    with places("a"), places("a"):
        with pytest.raises(Full):
            with places("a"):
                pass
        with places("b"):
            pass


def test_challenge_a_place_comes_back_after_an_error():
    places = share.Share(1)
    for _ in range(3):
        with pytest.raises(ZeroDivisionError), places("a"):
            1 / 0
    with places("a"):
        pass


def test_challenge_a_refused_request_takes_nothing():
    places = share.Share(1)
    with places("a"):
        for _ in range(3):
            with pytest.raises(Full), places("a"):
                pass
    with places("a"):
        pass


def test_challenge_the_app_answers_the_quiet_shop(shops, mock):
    import app
    app.app.state.share = share.Share(1)
    ticket, codes = {"text": "Order ord_0001 was charged twice."}, []

    async def go():
        import httpx2
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app.app), base_url="http://app") as web:
            async def one(key):
                r = await web.post("/v1/triage", json=ticket, headers={"Authorization": f"Bearer {key}"})
                codes.append((key, r.status_code))
            mock.delay = 0.3
            await asyncio.gather(one("test-key"), one("test-key"), one("test-key"), one("second-key"))
    # a gateway belongs to one event loop, so this test asks the app from inside the loop of the client
    try:
        shops.web.portal.call(go)
    finally:
        mock.delay = 0
    assert sorted(codes) == [("second-key", 200), ("test-key", 200), ("test-key", 503), ("test-key", 503)]
