import httpx2
import pytest

import stream_client
from stream_client import Incomplete, read_reply

HELLO = 'data: {"type":"delta","text":"Hello "}'
WORLD = 'data: {"type":"delta","text":"world"}'
DONE = 'data: {"type":"done"}'


def read(lines, shown=None):
    return read_reply(lines, (shown if shown is not None else []).append)


# Step 6: only done means complete
def test_read_complete_reply():
    shown = []
    assert read([HELLO, "", ": ping", "", WORLD, "", DONE, ""], shown) == "Hello world"
    assert shown == ["Hello ", "world"]


def test_read_stops_at_done():
    assert read([HELLO, DONE, WORLD]) == "Hello "


@pytest.mark.parametrize("lines", [[], [HELLO, WORLD], [HELLO, ": ping"]])
def test_read_without_done_is_incomplete(lines):
    with pytest.raises(Incomplete, match="without done"):
        read(lines)


def test_read_error_event_is_incomplete():
    with pytest.raises(Incomplete, match="busy"):
        read([HELLO, 'data: {"type":"error","code":"busy","retry":true}', DONE])


def test_read_ignores_events_it_does_not_know():
    assert read([HELLO, 'data: {"type":"new_in_2027"}', DONE]) == "Hello "


def test_read_lost_connection_is_incomplete():
    def lines():
        yield HELLO
        raise httpx2.RemoteProtocolError("gone")
    with pytest.raises(Incomplete, match="connection lost"):
        read(lines())


def test_no_server_is_incomplete(monkeypatch):
    monkeypatch.setenv("RESOLVEDESK_KEY", "x")
    monkeypatch.setattr(stream_client, "URL", "http://127.0.0.1:1")
    with pytest.raises(Incomplete, match="no connection"):
        stream_client.reply("hi", print)
