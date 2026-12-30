import asyncio
import json
import os
import socket
import threading
import time
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
import uvicorn

import app as module
import first_call
from app import Problem, app, problem_for
from triage import TriageError

KEY = "test-key"
TICKET = {"text": "Order ord_0001 was charged twice."}


@pytest.fixture(scope="module")
def running(server):
    """The app on a real port, because broken connections need a real network."""
    os.environ["RESOLVEDESK_KEY"] = KEY
    listener = socket.create_server(("127.0.0.1", 0))
    web = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=web.run, args=([listener],), daemon=True)
    thread.start()
    while not web.started:
        assert thread.is_alive(), "the app did not start"
        time.sleep(0.01)
    yield f"http://127.0.0.1:{listener.getsockname()[1]}"
    web.should_exit = True
    thread.join()


@pytest.fixture
def api(running, mock):
    mock.pace, mock.left = 0.005, 0
    with httpx2.Client(base_url=running, headers={"Authorization": f"Bearer {KEY}"}, timeout=20) as client:
        yield client


def soon(check) -> bool:
    """The app finishes its own work shortly after the last byte."""
    end = time.monotonic() + 1
    while not check() and time.monotonic() < end:
        time.sleep(0.01)
    return check()


def events(api) -> list[dict]:
    response = api.post("/v1/reply/stream", json=TICKET)
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


# Step 3: start
def test_start_shares_one_client(api):
    first = app.state.claude
    assert isinstance(first, anthropic.AsyncAnthropic) and first.max_retries == 2 and first.timeout == 60
    api.post("/v1/triage", json=TICKET)
    assert app.state.claude is first


def test_start_fails_without_a_key(monkeypatch):
    monkeypatch.delenv("RESOLVEDESK_KEY", raising=False)

    async def go():
        async with module.lifespan(app):
            pass
    with pytest.raises(KeyError):
        asyncio.run(go())


@pytest.mark.parametrize("path", ["/v1/triage", "/v1/reply/stream"])
@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Bearer क"}])
def test_start_no_call_without_the_right_key(running, mock, path, header):
    header = {name: value.encode() for name, value in header.items()}
    response = httpx2.post(running + path, json=TICKET, headers=header)
    assert response.status_code == 401 and mock.seen == []


def test_start_triage_answers(api):
    response = api.post("/v1/triage", json=TICKET)
    assert response.status_code == 200 and response.json()["category"] == "billing"


@pytest.mark.parametrize("text", ["", "x" * 20_001])
def test_start_bad_input_costs_nothing(api, mock, text):
    assert api.post("/v1/triage", json={"text": text}).status_code == 422
    assert mock.seen == []


# Step 4: the contract
@pytest.mark.parametrize("planned, status, code, retry", [
    (["429"] * 3, 503, "busy", True),
    (["529"] * 3, 503, "busy", True),
    (["500"] * 3, 503, "busy", True),
    (["html"], 503, "busy", True),
    (["504"] * 3, 504, "timeout", True),
    (["400"], 500, "our_fault", False),
    (["401"], 500, "our_fault", False),
    (["404"], 500, "our_fault", False),
    (["spend_limit"] * 3, 500, "our_fault", False),
    (["refusal"], 502, "needs_person", False)])
def test_contract(api, mock, planned, status, code, retry):
    mock.next = planned
    response = api.post("/v1/triage", json=TICKET)
    assert response.status_code == status
    assert response.json() == {"type": "error", "code": code, "retry": retry}  # nothing else gets out
    assert ("retry-after" in response.headers) == (status == 503)


def test_contract_has_a_total_deadline(api, mock, monkeypatch):
    monkeypatch.setattr(module, "TRIAGE_SECONDS", 0.2)
    mock.next = ["slow"]
    start = time.monotonic()
    response = api.post("/v1/triage", json=TICKET)
    assert response.status_code == 504 and time.monotonic() - start < 0.9


@pytest.mark.parametrize("error, code", [
    (httpx2.ReadTimeout("x"), "timeout"), (httpx2.RemoteProtocolError("x"), "busy"), (TriageError("x"), "needs_person"),
    (anthropic.InternalServerError("a web page", response=httpx2.Response(502, request=httpx2.Request("POST", "http://x")),
                                   body=None), "busy"),
    (anthropic.APITimeoutError(request=None), "timeout"), (anthropic.APIConnectionError(request=None), "busy")])
def test_contract_for_single_errors(error, code):
    assert problem_for(error)[1].code == code


def test_contract_writes_the_cause_to_the_log_only(api, mock, caplog):
    mock.next = ["400"]
    assert "planned failure" not in api.post("/v1/triage", json=TICKET).text
    assert "cause=BadRequestError" in caplog.text and "ord_0001" not in caplog.text


# Step 5: the stream
def test_stream_ends_with_done(api, mock):
    got = events(api)
    assert got[-1] == {"type": "done"} and {e["type"] for e in got[:-1]} == {"delta"}
    assert len(got) > 5 and "payment provider" in "".join(e["text"] for e in got[:-1])
    sent = mock.seen[0]
    assert sent["stream"] is True and "<ticket>" in sent["messages"][0]["content"] and sent["output_config"]["effort"] == "low"


def test_stream_sends_the_first_words_early(api, mock):
    mock.pace = 0.03
    start = time.monotonic()
    with api.stream("POST", "/v1/reply/stream", json=TICKET) as response:
        lines = response.iter_lines()
        next(line for line in lines if line.startswith("data:"))
        first = time.monotonic() - start
        list(lines)
    assert first < (time.monotonic() - start) / 2


@pytest.mark.parametrize("event, code, retry", [
    ("error_midway", "busy", True), ("drop", "busy", True), ("silent_end", "busy", True),
    ("refusal", "needs_person", False), ("empty", "needs_person", False)])
def test_stream_that_breaks_never_says_done(api, mock, event, code, retry):
    mock.next = [event]
    got = events(api)
    assert got[-1] == {"type": "error", "code": code, "retry": retry}
    assert "done" not in {e["type"] for e in got}
    assert len(mock.seen) == 1  # a started stream is not repeated


def test_stream_that_stands_still_ends_with_timeout(api, mock, monkeypatch):
    mock.next = ["stall", "stall"]
    assert events(api)[-1] == {"type": "done"}  # patient enough
    monkeypatch.setattr(app.state.claude, "timeout", 0.3)
    assert events(api)[-1] == {"type": "error", "code": "timeout", "retry": True}


def test_stream_cut_off_by_the_limit_never_says_done(api, monkeypatch):
    request = first_call.request
    monkeypatch.setattr(first_call, "request", lambda messages, **o: request(messages, **o | {"max_tokens": 30}))
    got = events(api)
    assert got[0]["type"] == "delta" and got[-1]["code"] == "needs_person"


@pytest.mark.parametrize("planned, status", [(["529"] * 3, 503), (["400"], 500), (["html"], 503)])
def test_stream_failure_before_the_200_has_a_status(api, mock, planned, status):
    mock.next = planned
    response = api.post("/v1/reply/stream", json=TICKET)
    assert response.status_code == status and Problem.model_validate(response.json())


def test_stream_is_repeated_by_the_sdk_only_before_the_first_event(api, mock):
    mock.next = ["529"]
    assert events(api)[-1] == {"type": "done"}
    assert len(mock.seen) == 2


def test_stream_stops_claude_if_the_reader_leaves(api, mock, caplog):
    mock.pace = 0.05
    with api.stream("POST", "/v1/reply/stream", json=TICKET) as response:
        next(line for line in response.iter_lines() if line.startswith("data:"))
    assert soon(lambda: mock.left == 1)  # the whole answer would take almost 2 seconds
    assert soon(lambda: "ended early" in caplog.text and "cost=unknown" in caplog.text)


def test_stream_logs_the_cost(api, caplog):
    caplog.set_level("INFO", "claude")
    events(api)
    assert soon(lambda: "stop=end_turn" in caplog.text and "request_id=req_mock_" in caplog.text)


def test_stream_events_are_in_the_docs(api):
    docs = api.get("/openapi.json").json()
    content = docs["paths"]["/v1/reply/stream"]["post"]["responses"]["200"]["content"]["text/event-stream"]
    assert all(name in json.dumps(content) for name in ("Delta", "Done", "Problem"))
    assert "Triage" in json.dumps(docs["paths"]["/v1/triage"]["post"]["responses"]["200"])
    assert "Problem" in json.dumps(docs["paths"]["/v1/triage"]["post"]["responses"]["503"])


def test_stream_reports_an_error_of_the_http_library():
    async def broken():
        yield "Hello "
        raise httpx2.RemoteProtocolError("gone")

    async def go():
        return [event async for event in module.stream_reply(SimpleNamespace(text_stream=broken()))]
    assert [event.type for event in asyncio.run(go())] == ["delta", "error"]


def test_stream_logs_the_cost_even_if_nobody_checks_the_message(mock, caplog):
    caplog.set_level("INFO", "claude")

    async def go():
        async with anthropic.AsyncAnthropic() as client:
            async with first_call.stream_claude(client, [{"role": "user", "content": "Hi"}]) as stream:
                async for _ in stream.text_stream:
                    pass
    asyncio.run(go())
    assert "stop=end_turn" in caplog.text
