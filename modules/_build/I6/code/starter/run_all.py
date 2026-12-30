"""Starts the four programs of the lab, and starts the worker again if it dies. Ctrl+C stops all of them.

python run_all.py

Settings: MOCK_PORT (9002) and all settings of the programs, such as MOCK_DELAY. The secrets below are for this lab.
They protect nothing, since they stand in a public file."""
import os
import subprocess
import sys
import tempfile
import time

from orders_auth import add_client

MOCK_PORT = os.getenv("MOCK_PORT", "9002")
LAB = {"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{MOCK_PORT}", "ANTHROPIC_API_KEY": "not-a-real-key",
       "RESOLVEDESK_KEY": "dev-key", "WEBHOOK_SECRET": "whsec_bGFiLW9ubHktc2VjcmV0LW5vdC1mb3ItcmVhbC11c2U=",
       "TRACE_DIR": "traces", "ORDERS_FAIL_RATE": "0", "ORDERS_SLOW_RATE": "0", "LEASE_SECONDS": "20",
       "RETRY_SECONDS": "1"}


def web(app: str, port: str) -> list[str]:
    return [sys.executable, "-m", "uvicorn", app, "--port", port, "--log-level", "warning"]


def main() -> None:
    env = {**LAB, **os.environ}
    # A new database for each start: new logins, and no refunds from the last time. Jobs stay in jobs.db.
    env["ORDERS_DB"] = os.path.join(tempfile.mkdtemp(), "orders.db")

    def login(name: str, *scopes: str) -> dict:
        return {**env, "ORDERS_CLIENT_ID": name, "ORDERS_CLIENT_SECRET": add_client(env["ORDERS_DB"], name, scopes)}

    app = login("resolvedesk", "orders:read")
    worker = login("resolvedesk-refunds", "orders:read", "refunds:write")
    running = [subprocess.Popen(web("orders_api:app", "9001"), env=env),
               subprocess.Popen(web("mock_claude:app", MOCK_PORT), env=env),
               subprocess.Popen(web("app:app", "9003"), env=app)]
    try:
        while True:
            running.append(subprocess.Popen([sys.executable, "worker.py"], env=worker))
            print(f"worker has process ID {running[-1].pid}", flush=True)
            while running[-1].poll() is None:
                time.sleep(0.5)
                if any(program.poll() is not None for program in running[:3]):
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
    main()
