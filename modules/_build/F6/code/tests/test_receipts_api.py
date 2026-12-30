import json
import os
import socket
import threading
import time

import httpx
import httpx2
import pytest
import uvicorn

from make_receipts import make
from media import BadFile
from repair import RepairFailed
from token_client import TokenError
from triage import TriageError

KEY = "test-key"


@pytest.fixture(scope="session")
def folder(tmp_path_factory):
    path = tmp_path_factory.mktemp("receipts")
    make(path)
    return path


def serve(app) -> tuple[uvicorn.Server, threading.Thread, str]:
    listener = socket.create_server(("127.0.0.1", 0))
    web = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=web.run, args=([listener],), daemon=True)
    thread.start()
    while not web.started:
        assert thread.is_alive(), "the server did not start"
        time.sleep(0.01)
    return web, thread, f"http://127.0.0.1:{listener.getsockname()[1]}"


@pytest.fixture(scope="module")
def orders(tmp_path_factory):
    """The real mock Orders API from F1 and F2, without its planned bad days."""
    import orders_api
    import orders_auth
    path = str(tmp_path_factory.mktemp("db") / "orders.db")
    state = orders_api.app.state
    before = state.db_path, state.chaos.fail_rate, state.chaos.slow_rate
    state.db_path, state.chaos.fail_rate, state.chaos.slow_rate = path, 0, 0
    os.environ["ORDERS_CLIENT_ID"] = "resolvedesk"
    os.environ["ORDERS_CLIENT_SECRET"] = orders_auth.add_client(path, "resolvedesk", ["orders:read"])
    web, thread, url = serve(orders_api.app)
    yield state, url
    web.should_exit = True
    thread.join()
    state.db_path, state.chaos.fail_rate, state.chaos.slow_rate = before


@pytest.fixture(scope="module")
def running(server, orders):
    import app as module
    os.environ["RESOLVEDESK_KEY"] = KEY
    original = module.orders_http
    module.orders_http = lambda: original(orders[1])
    web, thread, url = serve(module.app)
    yield url
    web.should_exit = True
    thread.join()
    module.orders_http = original


@pytest.fixture
def api(running, mock):
    with httpx2.Client(base_url=running, headers={"Authorization": f"Bearer {KEY}"}, timeout=20) as client:
        yield client


def send(api, path, customer="cust_001", **more):
    return api.post("/v1/receipts", files={"file": ("x", path.read_bytes())}, data={"customer_id": customer}, **more)


# Step 6: the endpoint
@pytest.mark.parametrize("n, name, reasons", [
    (1, "01_sharp.png", []), (3, "03_phone.jpg", []), (1, "receipt.pdf", []),
    (8, "08_smudged.png", ["currency_unreadable", "total_unreadable"]),
    (9, "09_changed_total.png", ["total_differs"]), (10, "10_instruction.png", ["total_differs"])])
def test_endpoint(api, folder, n, name, reasons):
    response = send(api, folder / name, f"cust_{n:03d}")
    assert response.status_code == 200
    assert response.json()["reasons"] == reasons
    assert response.json()["decision"] == ("needs_person" if reasons else "matches")


def test_endpoint_does_not_show_the_order_of_somebody_else(api, folder):
    assert send(api, folder / "01_sharp.png", "cust_002").json()["reasons"] == ["order_not_found"]


def test_endpoint_catches_a_misread_digit(api, mock, folder):
    mock.next = ["misread"]
    assert send(api, folder / "01_sharp.png").json()["reasons"] == ["total_differs"]


@pytest.mark.parametrize("name, status, code", [
    ("fake.pdf", 400, "not_supported"), ("cut_off.png", 400, "damaged"), ("locked.pdf", 400, "password"),
    ("policy.pdf", 400, "too_many_pages"), ("bomb.png", 413, "too_large")])
def test_endpoint_refuses_bad_files_for_free(api, mock, folder, name, status, code):
    response = send(api, folder / name)
    assert (response.status_code, response.json()) == (status, {"type": "error", "code": code, "retry": False})
    assert mock.seen == []


def test_endpoint_stops_reading_a_huge_body(api, mock, folder, monkeypatch):
    monkeypatch.setattr("app.file_block", lambda data: pytest.fail("the whole body was read"))
    assert send(api, folder / "big.png").status_code == 413 and mock.seen == []


@pytest.mark.parametrize("customer", ["", "ord_0001", "cust_001 OR 1=1"])
def test_endpoint_checks_the_customer(api, mock, folder, customer):
    assert send(api, folder / "01_sharp.png", customer).status_code == 422 and mock.seen == []


def test_endpoint_needs_the_key(running, mock, folder):
    with httpx2.Client(base_url=running) as client:
        assert send(client, folder / "01_sharp.png").status_code == 401 and mock.seen == []


@pytest.mark.parametrize("planned, status, code", [
    (["refusal"], 502, "needs_person"), (["model_context_window_exceeded"], 502, "needs_person"),
    (["529"] * 3, 503, "busy"), (["400"], 500, "our_fault")])
def test_endpoint_keeps_the_contract(api, mock, folder, planned, status, code):
    mock.next = planned
    response = send(api, folder / "01_sharp.png")
    assert (response.status_code, response.json()["code"]) == (status, code)


def test_endpoint_orders_api_down_is_not_a_missing_order(api, folder, orders, monkeypatch):
    monkeypatch.setattr(orders[0].chaos, "fail_rate", 1.0)
    monkeypatch.setattr("crm_client.CRMClient.RETRYABLE", set())
    response = send(api, folder / "01_sharp.png")
    assert (response.status_code, response.json()["code"], response.json()["retry"]) == (503, "busy", True)


def test_endpoint_unpacks_pixels_in_a_thread(api, folder, monkeypatch):
    import app as module
    threads, original = [], module.file_block
    monkeypatch.setattr(module, "file_block", lambda data: threads.append(threading.current_thread()) or original(data))
    send(api, folder / "01_sharp.png")
    assert threads and not threads[0].name.startswith("Thread-")  # the app itself runs in a Thread-


def failure(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "http://orders")
    return httpx.HTTPStatusError("x", request=request, response=httpx.Response(status, request=request))


@pytest.mark.parametrize("error, status, code", [
    (BadFile("password"), 400, "password"), (BadFile("too_large"), 413, "too_large"),
    (RepairFailed("x"), 502, "needs_person"), (TriageError("x"), 502, "needs_person"),
    (httpx.ConnectTimeout("x"), 504, "timeout"), (httpx.ConnectError("x"), 503, "busy"), (TokenError("x"), 503, "busy"),
    (failure(429), 503, "busy"), (failure(502), 503, "busy"), (failure(401), 500, "our_fault"),
    (failure(403), 500, "our_fault"), (TimeoutError(), 504, "timeout")])
def test_endpoint_one_contract_for_two_apis(error, status, code):
    from app import FAILURES, classify
    assert isinstance(error, FAILURES)
    got, problem = classify(error)
    assert (got, problem.code, problem.retry) == (status, code, status in (503, 504))


# Supplied: F4 and F5 still work
def test_supplied_triage_and_stream(api):
    ticket = {"text": "Order ord_0001 was charged twice."}
    assert api.post("/v1/triage", json=ticket).json()["category"] == "billing"
    events = [json.loads(line[5:]) for line in api.post("/v1/reply/stream", json=ticket).text.splitlines()
              if line.startswith("data:")]
    assert events[-1]["type"] == "done"


def test_supplied_cost_report():
    from cost_report import report
    log = "claude request_id=a cost=$0.010000 seconds=1\nINFO: other\nclaude request_id=b cost=$0.030000 seconds=1\n"
    assert report(log, 2) == "2 calls, $0.0400 in total, $0.02000 for each ticket"
    assert "TOO LOW: 1 calls" in report(log + "claude stream ended early request_id=c out=unknown cost=unknown seconds=2", 2)
