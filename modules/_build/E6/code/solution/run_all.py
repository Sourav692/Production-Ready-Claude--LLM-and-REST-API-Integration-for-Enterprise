"""Starts ResolveDesk with one command: five servers and the worker. Ctrl+C stops all of them.

python run_all.py          everything talks to mocks and costs nothing
python run_all.py --real   Claude is real, with your own login. Costs money. All other systems are still mocks

Data goes into the current folder: jobs.db, orders.db, spend.db and traces.
Settings that you can change: MOCK_PORT (9002), MOCK_DELAY, MOCK_PER_SECOND, ORDERS_FAIL_RATE, LEASE_SECONDS, RETRY_SECONDS."""
import argparse
import os
import signal
import sys
import time

from anthropic import Anthropic, AnthropicError

from stack import FAKE_KEY, FIXED, Stack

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


def main(real: bool) -> None:
    if real:
        check_login()
        print("REAL CLAUDE: every ticket costs money. Do not run ramp.py now, because it sends many tickets at once.\n", flush=True)
    with Stack(".", show=True, real=real) as stack:
        print("ResolveDesk is running. In a second terminal, set these and send a ticket:\n")
        for name in FOR_THE_SHOP[:2] if real else FOR_THE_SHOP:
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
    parser.add_argument("--real", action="store_true", help="the real Claude API. Costs money")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))  # a plain kill must not leave the servers behind
    try:
        main(args.real)
    except KeyboardInterrupt:
        print("stopped")
