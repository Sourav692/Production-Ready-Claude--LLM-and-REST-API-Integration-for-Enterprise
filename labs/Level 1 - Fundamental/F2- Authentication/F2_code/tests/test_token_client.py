import asyncio
import logging

import httpx
import pytest

BASE = "http://t"


class Server:
    """A pretend token endpoint and API. It accepts only its newest token."""

    def __init__(self, *token_answers):
        self.answers = list(token_answers)  # used up first, then normal answers
        self.token_calls, self.api_calls, self.current = 0, 0, None

    async def __call__(self, request):
        await asyncio.sleep(0)  # let other tasks run, as a real network would
        if request.url.path == "/oauth/token":
            self.token_calls += 1
            await asyncio.sleep(0.01)
            if self.answers:
                answer = self.answers.pop(0)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            self.current = f"token-{self.token_calls}"
            return httpx.Response(200, json={"access_token": self.current, "expires_in": 60})
        self.api_calls += 1
        good = request.headers.get("authorization") == f"Bearer {self.current}"
        return httpx.Response(200 if good else 401, json={})


def run(server, scenario, early=10):
    """Run scenario(http, tokens, clock). Move time forward with clock[0] += seconds."""
    from token_client import BearerAuth, TokenCache

    async def go():
        clock = [1000.0]
        transport = httpx.MockTransport(server)
        async with httpx.AsyncClient(transport=transport, base_url=BASE) as login:
            tokens = TokenCache(login, "resolvedesk", "s3cret-value", early=early,
                                clock=lambda: clock[0])
            async with httpx.AsyncClient(transport=transport, base_url=BASE,
                                         auth=BearerAuth(tokens, BASE)) as http:
                return await scenario(http, tokens, clock)
    return asyncio.run(go())


@pytest.fixture
def no_wait(monkeypatch):
    waits, real = [], asyncio.sleep

    async def sleep(seconds):
        waits.append(seconds)
        await real(0)

    monkeypatch.setattr("token_client.asyncio.sleep", sleep)
    return waits


# --- the cache
def test_cache_50_tasks_fetch_one_token():
    server = Server()

    async def scenario(http, tokens, clock):
        first = await asyncio.gather(*(tokens.get() for _ in range(50)))
        clock[0] += 55  # old: all 50 need a new token at the same moment
        second = await asyncio.gather(*(tokens.get() for _ in range(50)))
        return set(first), set(second)

    assert run(server, scenario) == ({"token-1"}, {"token-2"})
    assert server.token_calls == 2


def test_cache_refreshes_before_expiry():
    server = Server()

    async def scenario(http, tokens, clock):
        seen = [await tokens.get()]
        for step in (49, 2):  # age 49 s: keep. Age 51 s: replace, 9 s before the end
            clock[0] += step
            seen.append(await tokens.get())
        return seen

    assert run(server, scenario) == ["token-1", "token-1", "token-2"]


def test_cache_retries_a_busy_login(no_wait):
    server = Server(httpx.Response(429, headers={"Retry-After": "7"}), httpx.ReadTimeout("slow"))

    async def scenario(http, tokens, clock):
        return await tokens.get()

    assert run(server, scenario) == "token-3"
    assert 7 in no_wait


@pytest.mark.parametrize("answer", [
    httpx.Response(401, json={"error": "invalid_client"}), httpx.Response(200, text="<html>"),
    httpx.Response(200, json=[]), httpx.Response(200, json={"access_token": "x"})])
def test_cache_wrong_secret_is_tried_once(answer):
    """50 tasks wait. One login attempt fails, and all 50 fail with it."""
    from token_client import TokenError
    server = Server(answer)

    async def scenario(http, tokens, clock):
        results = await asyncio.gather(*(tokens.get() for _ in range(50)), return_exceptions=True)
        assert all(isinstance(r, TokenError) for r in results)
        assert "s3cret-value" not in str(results)
        clock[0] += 6  # later it tries again
        return await tokens.get()

    assert run(server, scenario) == "token-2"


# --- using the token
def test_bearer_401_gets_one_new_token():
    server = Server()

    async def scenario(http, tokens, clock):
        await http.get("/v1/orders")
        server.current = "server restarted with a new key"
        return [r.status_code for r in await asyncio.gather(
            *(http.post("/v1/x", json={"a": 1}) for _ in range(50)))]

    assert run(server, scenario) == [200] * 50
    assert server.token_calls == 2


def test_bearer_second_401_is_returned():
    server = Server()

    async def scenario(http, tokens, clock):
        async def always_401(request):
            if request.url.path == "/oauth/token":
                return await server(request)
            server.api_calls += 1
            return httpx.Response(401)
        http._transport = httpx.MockTransport(always_401)
        return (await http.get("/v1/orders")).status_code

    assert run(server, scenario) == 401
    assert server.api_calls == 2  # once, then once more


def test_bearer_token_stays_on_its_own_host():
    from token_client import TokenError
    server = Server()

    async def scenario(http, tokens, clock):
        with pytest.raises(TokenError):
            await http.get("http://evil.example/v1/orders?cursor=2")

    run(server, scenario)
    assert server.api_calls == 0


def test_bearer_logs_hold_no_token(caplog):
    caplog.set_level(logging.DEBUG)

    async def scenario(http, tokens, clock):
        await http.get("/v1/orders")

    run(Server(), scenario)
    assert "new token" in caplog.text
    assert "token-1" not in caplog.text and "s3cret-value" not in caplog.text


# --- everything together
def test_whole_path_with_the_course_client(app, monkeypatch):
    from crm_client import CRMClient
    from orders_auth import add_client
    from token_client import BearerAuth, TokenCache
    secret = add_client(app.state.db_path, "resolvedesk", ["orders:read", "refunds:write"])

    async def go():
        transport = httpx.ASGITransport(app)
        async with httpx.AsyncClient(transport=transport, base_url=BASE) as login:
            tokens = TokenCache(login, "resolvedesk", secret)
            async with httpx.AsyncClient(transport=transport, base_url=f"{BASE}/v1",
                                         auth=BearerAuth(tokens, BASE)) as http:
                crm = CRMClient(http)
                orders = await asyncio.gather(*(crm.get_order("ord_0001") for _ in range(50)))
                refund = await crm.refund("ord_0001", 100, key="k1")
                return orders, refund, tokens.calls

    orders, refund, calls = asyncio.run(go())
    assert len(orders) == 50 and refund["amount"] == 100
    assert calls == {200: 1}
