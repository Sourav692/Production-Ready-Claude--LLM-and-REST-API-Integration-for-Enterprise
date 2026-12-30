"""Starts ResolveDesk with one command: five servers and the worker. Ctrl+C stops all of them.

python run_all.py          everything talks to mocks and costs nothing
python run_all.py --real   Claude is real, with your own login. Costs money. All other systems are still mocks
python run_all.py --openrouter   Claude comes through openrouter.py, which must run already. Costs money too

Data goes into the current folder: jobs.db, orders.db, spend.db and traces.
Settings that you can change: MOCK_PORT (9002), MOCK_DELAY, MOCK_PER_SECOND, ORDERS_FAIL_RATE, LEASE_SECONDS, RETRY_SECONDS."""
import argparse
import os
import signal
import sys
import time

import httpx
from anthropic import Anthropic, AnthropicError

from stack import BRIDGE, FAKE_KEY, FIXED, Stack

FOR_THE_SHOP = ("RESOLVEDESK_KEY", "WEBHOOK_SECRET", "ANTHROPIC_BASE_URL")


def check_login() -> None:
    """One free request. Without a working login, we stop before anything starts."""
    os.environ.pop("ANTHROPIC_BASE_URL", None)
    if os.environ.get("ANTHROPIC_API_KEY") == FAKE_KEY:
        del os.environ["ANTHROPIC_API_KEY"]
    try:
        with Anthropic(timeout=20) as client:
            client.models.list(limit=1)
    except (AnthropicError, TypeError) as e:  # TypeError: there is no login at all
        sys.exit(f"No access to the real Claude API: {type(e).__name__}. Sign in with ant auth login, or set ANTHROPIC_API_KEY.")


def check_bridge() -> None:
    """Free: only the bridge answers, and OpenRouter hears nothing."""
    try:
        found = httpx.get(BRIDGE, timeout=5).json() == {"bridge": "openrouter"}
    except (httpx.HTTPError, ValueError):
        found = False
    if not found:
        sys.exit(f"openrouter.py does not answer at {BRIDGE}. Start it in another terminal first.")


def main(claude: str) -> None:
    if claude != "mock":
        check_login() if claude == "real" else check_bridge()
        print(f"{'REAL CLAUDE' if claude == 'real' else 'OPENROUTER'}: every ticket costs money. Do not run ramp.py now, because it sends many tickets at once.\n", flush=True)
    with Stack(".", show=True, claude=claude) as stack:
        print("ResolveDesk is running. In a second terminal, set these and send a ticket:\n")
        for name in FOR_THE_SHOP if claude == "mock" else FOR_THE_SHOP[:2]:
            print(f'  $env:{name}="{FIXED[name]}"' if sys.platform == "win32" else f"  export {name}={FIXED[name]}")
        print('  python shop.py send ticket_1 "Where is ord_0001?"\n  python shop.py poll evt_ticket_1\n', flush=True)
        while True:
            time.sleep(0.5)
            if gone := [name for name in stack.ports if stack.programs[name].poll() is not None]:
                sys.exit(f"{gone[0]} has stopped. See the message above.")
            if stack.programs["worker"].poll() is not None:
                print("the worker is gone, starting another one", flush=True)
                stack.start("worker")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--real", dest="claude", action="store_const", const="real", help="the real Claude API. Costs money")
    which.add_argument("--openrouter", dest="claude", action="store_const", const="openrouter", help="through openrouter.py. Costs money")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))  # a plain kill must not leave the servers behind
    try:
        main(args.claude or "mock")
    except KeyboardInterrupt:
        print("stopped")
