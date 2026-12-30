"""Read a streamed reply from ResolveDesk. Half a reply is not a reply."""
import json
import os
import sys
from collections.abc import Callable, Iterable

import httpx2

URL = os.getenv("RESOLVEDESK_URL", "http://127.0.0.1:9003")


# [read]
class Incomplete(Exception):
    """The reply did not arrive completely. Do not use any of it."""


def read_reply(lines: Iterable[str], show: Callable[[str], None]) -> str:
    parts = []
    try:
        for line in lines:
            if not line.startswith("data:"):
                continue  # empty lines, and ": ping"
            event = json.loads(line.removeprefix("data:"))
            match event["type"]:
                case "delta":
                    parts.append(event["text"])
                    show(event["text"])
                case "done":
                    return "".join(parts)
                case "error":
                    raise Incomplete(event["code"])
    except httpx2.TransportError as e:
        raise Incomplete(f"connection lost ({type(e).__name__})") from e
    raise Incomplete("the stream ended without done")
# [/read]


# [main]
def reply(ticket: str, show: Callable[[str], None]) -> str:
    headers = {"Authorization": f"Bearer {os.environ['RESOLVEDESK_KEY']}"}
    try:
        with httpx2.stream("POST", f"{URL}/v1/reply/stream", json={"text": ticket}, headers=headers,
                           timeout=30) as response:  # 30 seconds without any byte. A ping comes every 15
            if response.status_code != 200:
                raise Incomplete(f"{response.status_code} {response.read().decode()}")
            return read_reply(response.iter_lines(), show)
    except httpx2.TransportError as e:
        raise Incomplete(f"no connection ({type(e).__name__})") from e


if __name__ == "__main__":
    try:
        text = reply(" ".join(sys.argv[1:]) or "Order ord_0001 was charged twice.",
                     lambda piece: print(piece, end="", flush=True))
    except Incomplete as e:
        sys.exit(f"\n[incomplete, do not send: {e}]")
    print(f"\n[complete, {len(text)} characters]")
# [/main]
