"""pytest tests                     checks your code in starter/
pytest tests --target solution    checks the supplied solution

The tests start the mock on a free port. The real SDK talks to it over HTTP."""
import asyncio
import os
import socket
import sys
import tempfile
import threading
import time
from datetime import date
from pathlib import Path

import httpx
import pytest
import uvicorn
from anthropic import AsyncAnthropic
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

listener = socket.create_server(("127.0.0.1", 0))
MEMORY = InMemorySpanExporter()
SECRET = "whsec_dGVzdC1vbmx5LXdlYmhvb2stc2VjcmV0"  # "test-only-webhook-secret"  # not a real one. gitleaks:allow


def pytest_addoption(parser):
    parser.addoption("--target", default="starter", choices=["starter", "solution"])


def pytest_configure(config):
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / config.getoption("--target")))
    # Set before first_call is imported, so that no test can reach the real API.
    os.environ["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{listener.getsockname()[1]}"
    os.environ["ANTHROPIC_API_KEY"] = "not-a-real-key"
    os.environ["RESOLVEDESK_KEY"] = "test-key"
    os.environ["WEBHOOK_SECRET"] = os.environ["CALLBACK_SECRET"] = SECRET
    os.environ["ORDERS_CLIENT_ID"] = os.environ["ORDERS_CLIENT_SECRET"] = "nobody"  # the app needs some login to start
    for name in ("CLAUDE_MODEL", "TRACE_DIR", "RUN_LIVE", "ANTHROPIC_OPEN_TELEMETRY",
                 "ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE", "ANTHROPIC_OPEN_TELEMETRY_PROPAGATION", "ENTERPRISE_URL", "TENANT", "OLLAMA_MODEL",
                 *(name for name in os.environ if name.startswith("SECOND_SHOP_"))):
        os.environ.pop(name, None)
    os.environ["OLLAMA_URL"] = "http://127.0.0.1:9"  # nobody listens there
    os.environ["SPEND_DB"] = str(Path(tempfile.mkdtemp()) / "spend.db")
    os.environ["BATCH_DB"] = str(Path(tempfile.mkdtemp()) / "batch.db")
    os.environ["RELEASE_FILE"] = os.environ["PASSED_FILE"] = str(Path(tempfile.mkdtemp()) / "nothing.json")
    provider = TracerProvider()  # it can be set once for each process, so all tests share it
    provider.add_span_processor(SimpleSpanProcessor(MEMORY))
    trace.set_tracer_provider(provider)


@pytest.fixture(scope="session")
def server():
    from mock_claude import app
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, args=([listener],), daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield app.state
    server.should_exit = True
    thread.join()


@pytest.fixture
def mock(server):
    """mock.next plans events. mock.seen holds the requests that arrived. The cache is empty at the start of a test."""
    server.next, server.seen, server.slow_seconds = [], [], 1
    server.cache_seconds = 300
    server.cache.clear()
    server.down = set()
    server.quiet = False
    if "app" in sys.modules and hasattr(sys.modules["app"].app.state, "answers"):
        sys.modules["app"].app.state.answers.known.clear()  # a running app remembers the answers of the last test
    return server


@pytest.fixture
def slow(mock):
    """Every answer takes 0.2 seconds, so that requests really overlap."""
    mock.delay = 0.2
    yield mock
    mock.delay = 0


@pytest.fixture
def spans():
    """spans() gives the finished spans of this test, the first finished first. spans("name") only those."""
    MEMORY.clear()
    return lambda name=None: [s for s in MEMORY.get_finished_spans() if name in (None, s.name)]


@pytest.fixture
def claude():
    """Run something with a client that does not retry: claude(lambda client: ...)."""
    def run(work):
        async def go():
            async with AsyncAnthropic(max_retries=0) as client, asyncio.timeout(20):
                return await work(client)
        return asyncio.run(go())
    return run


@pytest.fixture(scope="session")
def ollama_server():
    import mock_ollama
    web, thread, url = serve(mock_ollama.app)
    yield mock_ollama.app.state, url
    web.should_exit = True
    thread.join()


@pytest.fixture
def ollama(ollama_server):
    """The mock of Ollama. ollama.seen holds what arrived. ollama.url is its address."""
    state, state.url = ollama_server
    state.seen, state.next = [], []
    return state


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def through(mock, ollama, tmp_path):
    """Run something with a gateway: through(lambda gate: ...). through.db is its spend.db, through.clock its clock."""
    import gateway
    import spend
    from tenants import Tenant

    def run(work, approved=("claude", "ollama"), dollars=5.0, address=None, **options):
        async def go():
            async with AsyncAnthropic(max_retries=0, base_url=address, timeout=options.pop("timeout", 10)) as client, \
                    httpx.AsyncClient(base_url=ollama.url) as local, asyncio.timeout(20):
                gate = gateway.Gateway(client, local, run.db, Tenant("test_shop", frozenset(approved), dollars),
                                       clock=run.clock, **options)
                return await work(gate)
        return asyncio.run(go())

    run.clock = Clock()
    with spend.connect(str(tmp_path / "spend.db")) as run.db:
        yield run


def serve(app) -> tuple[uvicorn.Server, threading.Thread, str]:
    listener = socket.create_server(("127.0.0.1", 0))
    web = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=web.run, args=([listener],), daemon=True)
    thread.start()
    while not web.started:
        assert thread.is_alive(), "the server did not start"
        time.sleep(0.01)
    return web, thread, f"http://127.0.0.1:{listener.getsockname()[1]}"


@pytest.fixture(scope="session")
def serving():
    return serve


@pytest.fixture(scope="module")
def orders(tmp_path_factory):
    """The mock Orders API from F1 and F2, without its planned bad days. Gives its state and its address."""
    import orders_api
    import orders_auth
    path = str(tmp_path_factory.mktemp("db") / "orders.db")
    state = orders_api.app.state
    before = state.db_path, state.chaos.fail_rate, state.chaos.slow_rate
    state.db_path, state.chaos.fail_rate, state.chaos.slow_rate = path, 0, 0
    state.auth.token_limit, limit = 10_000, state.auth.token_limit  # many tests log in, one after another
    os.environ["ORDERS_CLIENT_ID"] = "resolvedesk"
    os.environ["ORDERS_CLIENT_SECRET"] = orders_auth.add_client(path, "resolvedesk", ["orders:read"])
    web, thread, url = serve(orders_api.app)
    yield state, url
    web.should_exit = True
    thread.join()
    state.db_path, state.chaos.fail_rate, state.chaos.slow_rate = before
    state.auth.token_limit = limit


@pytest.fixture(scope="module")
def refunds(orders):
    """The login of the worker, which may refund. Gives the state of the Orders API and its address."""
    import orders_auth
    state, url = orders
    secret = orders_auth.add_client(state.db_path, "resolvedesk-refunds", ["orders:read", "refunds:write"])
    before = {name: os.environ[name] for name in ("ORDERS_CLIENT_ID", "ORDERS_CLIENT_SECRET")}
    os.environ |= {"ORDERS_CLIENT_ID": "resolvedesk-refunds", "ORDERS_CLIENT_SECRET": secret}
    yield state, url
    os.environ |= before


@pytest.fixture
def shops(orders, mock, jobs_db, ollama, monkeypatch, tmp_path):
    """The app with two shops. shops.web is a client without a key, shops.keys holds the keys, shops.secrets the secrets."""
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    import app
    import orders_auth
    from webhook import new_secret
    keys = {"demo_shop": "test-key", "second_shop": "second-key"}
    secrets = {"demo_shop": SECRET, "second_shop": new_secret()}
    login = orders_auth.add_client(orders[0].db_path, "resolvedesk@second_shop", ["orders:read"])
    for name, value in {"RESOLVEDESK_KEY": keys["demo_shop"], "SECOND_SHOP_RESOLVEDESK_KEY": keys["second_shop"],
                        "SECOND_SHOP_WEBHOOK_SECRET": secrets["second_shop"], "SPEND_DB": str(tmp_path / "spend.db"),
                        "SECOND_SHOP_ORDERS_CLIENT_ID": "resolvedesk@second_shop", "OLLAMA_URL": ollama.url,
                        "SECOND_SHOP_ORDERS_CLIENT_SECRET": login}.items():
        monkeypatch.setenv(name, value)
    real = app.orders_http
    monkeypatch.setattr(app, "orders_http", lambda **shop: real(orders[1], **shop))
    with TestClient(app.app, raise_server_exceptions=False) as web:
        yield SimpleNamespace(web=web, keys=keys, secrets=secrets)


@pytest.fixture(scope="module")
def enterprise_server():
    import mock_enterprise
    web, thread, url = serve(mock_enterprise.app)
    yield url
    web.should_exit = True
    thread.join()


@pytest.fixture
def company(enterprise_server, monkeypatch):
    """The mock of all enterprise systems with fresh data. company.requests holds what arrived."""
    import crm_client
    import mock_enterprise
    monkeypatch.setenv("ENTERPRISE_URL", enterprise_server)
    monkeypatch.setattr(crm_client.random, "uniform", lambda low, high: 0)  # no waiting before a repeat
    mock_enterprise.reset()
    return mock_enterprise.app.state


@pytest.fixture
def with_vendors(company):
    """Run something with the logged-in clients: with_vendors(lambda vendors: ...)."""
    from enterprise import connect

    def run(work):
        async def go():
            async with asyncio.timeout(10), connect() as vendors:
                return await work(vendors)
        return asyncio.run(go())
    return run


@pytest.fixture
def open_cases(with_vendors):
    """open_cases("jira", "712020:asha-01") gives the list of cases."""
    from enterprise import SYSTEMS

    def run(name, customer, **options):
        async def read(vendors):
            return [case async for case in SYSTEMS[name].cases(vendors[name], customer, **options)]
        return with_vendors(read)
    return run


@pytest.fixture
def scripted():
    """A Vendor whose system gives planned answers. scripted(answers, work) returns the result and the requests."""
    from enterprise import Vendor

    def run(answers, work, name="salesforce", **options):
        sent, answers = [], list(answers)

        def answer(request):
            sent.append(request)
            return answers.pop(0)

        async def go():
            async with asyncio.timeout(10), httpx.AsyncClient(
                    transport=httpx.MockTransport(answer), base_url="http://vendor", auth=("us", "secret")) as http:
                return await work(Vendor(http, name, **options))
        return asyncio.run(go()), sent
    return run


@pytest.fixture
def jobs_db(tmp_path, monkeypatch):
    """An empty queue for one test."""
    monkeypatch.setenv("JOBS_DB", str(tmp_path / "jobs.db"))
    monkeypatch.setenv("PAYMENTS_DB", str(tmp_path / "worker_payments.db"))
    if "ENTERPRISE_URL" not in os.environ:  # the worker needs an address to start. Nobody listens on this one
        monkeypatch.setenv("ENTERPRISE_URL", "http://127.0.0.1:9")
    import jobs
    with jobs.connect() as db:
        yield db


@pytest.fixture
def work(refunds, jobs_db, mock, monkeypatch):
    """Work on every job that is due, one after the other. Gives the status of each attempt."""
    import jobs
    import worker
    from crm_client import CRMClient
    from token_client import orders_http
    monkeypatch.setattr(worker, "RETRY_SECONDS", 0)
    mock.pace, mock.left, mock.delay = 0.005, 0, 0

    def run(most=20, **tools) -> list[str]:
        async def go():
            ends = []
            async with AsyncAnthropic(max_retries=0) as claude, orders_http(refunds[1]) as http, httpx.AsyncClient() as out:
                kit = worker.Tools(claude, CRMClient(http), out, jobs_db, **tools)
                while len(ends) < most and (job := jobs.claim(jobs_db, 60)):
                    await worker.work_on(kit, job)
                    ends.append(jobs_db.execute("SELECT status FROM jobs WHERE event_id = ?", (job.event_id,)).fetchone()[0])
            return ends
        return asyncio.run(go())
    yield run
    mock.delay = 0


@pytest.fixture
def ask(monkeypatch):
    """Ask for a SKU with planned answers. Gives the result or the exception, and the requests that were sent."""
    import crm_client
    from warehouse import Warehouse
    monkeypatch.setattr(crm_client.random, "uniform", lambda low, high: 0)

    def run(*answers, sku="SKU-1"):
        sent, left = [], list(answers)

        def answer(request):
            sent.append(request)
            one = left.pop(0)
            if isinstance(one, type):
                raise one("planned")
            return one

        async def go():
            async with httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://warehouse") as http:
                return await Warehouse(http).stock(sku)
        try:
            return asyncio.run(go()), sent
        except Exception as e:
            return e, sent
    return run


@pytest.fixture
def released(tmp_path, monkeypatch):
    """released(candidate="v2", percent=10) writes the release file. released.path is its place."""
    import release

    def write(**values):
        release.write(release.Release(**values))
    write.path = tmp_path / "release.json"
    monkeypatch.setenv("RELEASE_FILE", str(write.path))
    monkeypatch.setattr(release, "PASSED", tmp_path / "passed.json")
    monkeypatch.setattr(release, "last_good", None)
    return write


@pytest.fixture
def bank(tmp_path, monkeypatch):
    """bank(rows) delivers a file. Gives the path."""
    import payments
    monkeypatch.setattr(payments, "today", lambda: date(2026, 12, 29))

    def deliver(rows, day="2026-12-28", promised=None, name=None, encoding="utf-8",
                head="order_id,customer_id,payer,amount_inr,status\n"):
        path = tmp_path / (name or f"payments_{day}.csv")
        data = rows if isinstance(rows, bytes) else (head + rows).encode(encoding)
        path.write_bytes(data)
        if promised != "missing":
            Path(f"{path}.done").write_text(str(data.count(b"\n") - 1 if promised is None else promised))
        return path
    return deliver


@pytest.fixture
def db(tmp_path):
    import payments
    with payments.connect(str(tmp_path / "payments.db")) as db:
        yield db


@pytest.fixture
def night(through, monkeypatch, tmp_path):
    """batch.py with an empty batch.db. night(work) runs work(gate). Batches end at once. night.batches are those of the mock."""
    import batch
    import mock_batches
    monkeypatch.setattr(mock_batches, "SECONDS", 0)
    mock_batches.batches.clear()
    mock_batches.plan.clear()

    def run(work, **options):
        return through(work, **options)

    def add(*texts):
        with run.db:
            run.db.executemany("INSERT INTO tickets (id, text) VALUES (?, ?)",
                               [(f"t{i}", text) for i, text in enumerate(texts, 1)])

    def states():
        return {row["id"]: row["state"] for row in run.db.execute("SELECT id, state FROM tickets")}

    run.add, run.states, run.batches, run.plan = add, states, mock_batches.batches, mock_batches.plan
    run.spend = through
    with batch.connect(str(tmp_path / "batch.db")) as run.db:
        yield run


KEY = "k" * 40


@pytest.fixture(scope="module")
def tool_server(orders):
    """orders_mcp.py over HTTP, in front of the mock Orders API. Gives its address, its key and token(customer, ...)."""
    from types import SimpleNamespace

    import lab_server
    import orders_mcp
    state, url = orders
    with lab_server.orders_tools(url, KEY) as address:
        yield SimpleNamespace(url=address, key=KEY, orders=state,
                              token=lambda customer="cust_001", **o: orders_mcp.make_token(o.pop("key", KEY), customer, o.pop("url", address), **o))
