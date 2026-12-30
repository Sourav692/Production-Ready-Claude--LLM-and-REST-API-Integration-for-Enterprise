"""Starts the four programs of the lab, and starts the worker again if it dies. Ctrl+C stops all of them.

python run_all.py          Claude is the mock, and nothing costs money
python run_all.py --real   Claude is real, with your own login. Costs money. The Orders API stays local
python run_all.py --openrouter   Claude comes through openrouter.py, which must run already. Costs money too

Settings: MOCK_PORT (9002) and all settings of the programs, such as MOCK_DELAY. The secrets below are for this lab.
They protect nothing, since they stand in a public file."""
import argparse
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

from anthropic import Anthropic, AnthropicError

from orders_auth import add_client

MOCK_PORT = os.getenv("MOCK_PORT", "9002")
BRIDGE = "http://127.0.0.1:9006"  # openrouter.py of this course. It holds the key, and no program here sees it
FAKE_KEY = "not-a-real-key"
# Without --real, these two win over your terminal, so a real key never gets in by accident.
MOCK = {"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{MOCK_PORT}", "ANTHROPIC_API_KEY": FAKE_KEY}
# Short times for a mock that answers at once. The real Claude gets the usual times of worker.py.
FAST = {"LEASE_SECONDS": "20", "RETRY_SECONDS": "1"}
LAB = {"RESOLVEDESK_KEY": "dev-key", "WEBHOOK_SECRET": "whsec_bGFiLW9ubHktc2VjcmV0LW5vdC1mb3ItcmVhbC11c2U=",
       "TRACE_DIR": "traces", "ORDERS_FAIL_RATE": "0", "ORDERS_SLOW_RATE": "0"}


def web(app: str, port: str) -> list[str]:
    return [sys.executable, "-m", "uvicorn", app, "--port", port, "--log-level", "warning"]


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
        with urllib.request.urlopen(BRIDGE, timeout=5) as reply:
            found = b'"openrouter"' in reply.read(100)
    except OSError:
        found = False
    if not found:
        sys.exit(f"openrouter.py does not answer at {BRIDGE}. Start it in another terminal first.")


def main(claude: str) -> None:
    if claude == "real":
        check_login()
        env = {**LAB, **os.environ}
        print("REAL CLAUDE: every ticket costs money", flush=True)
    elif claude == "openrouter":
        check_bridge()
        env = {**LAB, **os.environ, **MOCK, "ANTHROPIC_BASE_URL": BRIDGE}
        print("OPENROUTER: every ticket costs money", flush=True)
    else:
        env = {**LAB, **FAST, **os.environ, **MOCK}
    # A new database for each start: new logins, and no refunds from the last time. Jobs stay in jobs.db.
    env["ORDERS_DB"] = os.path.join(tempfile.mkdtemp(), "orders.db")

    def login(name: str, *scopes: str) -> dict:
        return {**env, "ORDERS_CLIENT_ID": name, "ORDERS_CLIENT_SECRET": add_client(env["ORDERS_DB"], name, scopes)}

    app = login("resolvedesk", "orders:read")
    worker = login("resolvedesk-refunds", "orders:read", "refunds:write")
    servers = [subprocess.Popen(web("orders_api:app", "9001"), env=env),
               subprocess.Popen(web("app:app", "9003"), env=app)]
    if claude == "mock":
        servers.append(subprocess.Popen(web("mock_claude:app", MOCK_PORT), env=env))
    running = [*servers]
    try:
        while True:
            running.append(subprocess.Popen([sys.executable, "worker.py"], env=worker))
            print(f"worker has process ID {running[-1].pid}", flush=True)
            while running[-1].poll() is None:
                time.sleep(0.5)
                if any(program.poll() is not None for program in servers):
                    sys.exit("One of the servers has stopped. Is its port taken? See the message above.")
            print("the worker is gone, starting another one", flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for program in running:
            if program.poll() is None:
                program.terminate()
        for program in running:
            program.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--real", dest="claude", action="store_const", const="real", help="the real Claude API. Costs money")
    which.add_argument("--openrouter", dest="claude", action="store_const", const="openrouter", help="through openrouter.py. Costs money")
    main(parser.parse_args().claude or "mock")
