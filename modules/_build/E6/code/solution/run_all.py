"""Starts ResolveDesk with one command: five servers and the worker. Ctrl+C stops all of them.

python run_all.py

Data goes into the current folder: jobs.db, orders.db, spend.db and traces. Everything talks to mocks and costs nothing.
Settings that you can change: MOCK_PORT (9002), MOCK_DELAY, MOCK_PER_SECOND, ORDERS_FAIL_RATE, LEASE_SECONDS, RETRY_SECONDS."""
import signal
import sys
import time

from stack import FIXED, PORTS, Stack

FOR_THE_SHOP = ("RESOLVEDESK_KEY", "WEBHOOK_SECRET", "ANTHROPIC_BASE_URL")


def main() -> None:
    with Stack(".", show=True) as stack:
        print("ResolveDesk is running. In a second terminal, set these and send a ticket:\n")
        for name in FOR_THE_SHOP:
            print(f'  $env:{name}="{FIXED[name]}"' if sys.platform == "win32" else f"  export {name}={FIXED[name]}")
        print('  python shop.py send ticket_1 "Where is ord_0001?"\n  python shop.py poll evt_ticket_1\n', flush=True)
        while True:
            time.sleep(0.5)
            if gone := [name for name in PORTS if stack.programs[name].poll() is not None]:
                sys.exit(f"{gone[0]} has stopped. See the message above.")
            if stack.programs["worker"].poll() is not None:
                print("the worker is gone, starting another one", flush=True)
                stack.start("worker")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))  # a plain kill must not leave the servers behind
    try:
        main()
    except KeyboardInterrupt:
        print("stopped")
