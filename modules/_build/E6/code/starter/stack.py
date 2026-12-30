"""Starts all programs of ResolveDesk with settings for this computer. run_all.py and drills.py use it.

The secrets below protect nothing, since they stand in a public file. The programs can only reach the mocks,
except with claude="real" or claude="openrouter": then Claude is real, and everything else is still a mock."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

from orders_auth import add_client

HERE = Path(__file__).resolve().parent
MOCK_PORT = int(os.getenv("MOCK_PORT", 9002))
BRIDGE = "http://127.0.0.1:9006"  # openrouter.py of this course. It holds the key, and no program here sees it
PORTS = {"orders_api": 9001, "mock_claude": MOCK_PORT, "mock_enterprise": 9000, "app": 9003, "shop": 9004}
SECRET = "whsec_bGFiLW9ubHktc2VjcmV0LW5vdC1mb3ItcmVhbC11c2U="  # gitleaks:allow
SECOND = "whsec_c2Vjb25kLXNob3AtbGFiLW9ubHktbm90LXJlYWw="  # gitleaks:allow
SHOPS = {"": "", "SECOND_SHOP_": "@second_shop"}  # the start of its settings, the end of its logins

# [settings]
FAKE_KEY = "not-a-real-key"
FIXED = {  # nobody can change these from outside, so a real key or a real address never gets in by accident
    "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{MOCK_PORT}", "ANTHROPIC_API_KEY": FAKE_KEY,
    "ENTERPRISE_URL": "http://127.0.0.1:9000", "OLLAMA_URL": "http://127.0.0.1:9",  # nobody listens there
    "RESOLVEDESK_KEY": "dev-key", "WEBHOOK_SECRET": SECRET, "CALLBACK_SECRET": SECRET,
    "SECOND_SHOP_RESOLVEDESK_KEY": "dev-key-2", "SECOND_SHOP_WEBHOOK_SECRET": SECOND,
    "CALLBACK_URL": "http://127.0.0.1:9004/callbacks", "PYTHONUNBUFFERED": "1"}
USUAL = {"ORDERS_FAIL_RATE": "0", "ORDERS_SLOW_RATE": "0", "LEASE_SECONDS": "20", "RETRY_SECONDS": "1"}  # you can
FILES = {"ORDERS_DB": "orders.db", "JOBS_DB": "jobs.db", "SPEND_DB": "spend.db", "PAYMENTS_DB": "payments.db",
         "RELEASE_FILE": "release.json", "PASSED_FILE": "passed.json", "TRACE_DIR": "traces"}
NOT_REAL = ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY")  # left out with claude="real"
# [/settings]


# [stack]
class Stack:
    """with Stack(folder) as stack: everything runs, and all data is in the folder. Afterwards, everything is stopped."""

    def __init__(self, folder: str | Path, show: bool = False, claude: str = "mock", **settings: str):
        self.folder, self.show, self.programs = Path(folder).resolve(), show, {}
        self.ports = {name: port for name, port in PORTS.items() if claude == "mock" or name != "mock_claude"}
        files = {name: str(self.folder / file) for name, file in FILES.items()}
        usual, outside, fixed = dict(USUAL), dict(os.environ), dict(FIXED)
        if claude != "mock":  # the usual times of worker.py: a real answer takes longer than one of the mock
            del usual["LEASE_SECONDS"], usual["RETRY_SECONDS"]
        if claude == "openrouter":
            fixed["ANTHROPIC_BASE_URL"] = BRIDGE
        if claude == "real":  # your own login
            for name in NOT_REAL:
                del fixed[name]
            outside.pop("ANTHROPIC_BASE_URL", None)
            if outside.get("ANTHROPIC_API_KEY") == FAKE_KEY:
                del outside["ANTHROPIC_API_KEY"]
        self.env = {**usual, **outside, **files, **fixed, **settings}
        for name in ("TENANT", "CLAUDE_MODEL", "RUN_LIVE", "SHOP_PLAN"):
            self.env.pop(name, None)
        self.logins = {"app": self.login("resolvedesk", "orders:read"),
                       "worker": self.login("resolvedesk-refunds", "orders:read", "refunds:write")}

    def login(self, name: str, *scopes: str) -> dict[str, str]:
        found = {}
        for start, end in SHOPS.items():
            found[f"{start}ORDERS_CLIENT_ID"] = name + end
            found[f"{start}ORDERS_CLIENT_SECRET"] = add_client(self.env["ORDERS_DB"], name + end, scopes)
        return found

    def start(self, name: str) -> subprocess.Popen:
        command = ["worker.py"] if name == "worker" else [
            "-m", "uvicorn", f"{name}:app", "--port", str(PORTS[name]), "--log-level", "warning"]
        with open(self.folder / f"{name}.log", "a", encoding="utf-8") as log:
            self.programs[name] = subprocess.Popen(
                [sys.executable, *command], cwd=HERE, env=self.env | self.logins.get(name, {}),
                stdout=None if self.show else log, stderr=None if self.show else subprocess.STDOUT)
        return self.programs[name]

    def __enter__(self) -> "Stack":
        for name, port in self.ports.items():
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    sys.exit(f"Port {port} is taken, and {name} needs it. Stop the other program first.")
        try:
            for name in self.ports:
                self.start(name)
            for name, port in self.ports.items():
                self.wait_for(name, port)
            self.start("worker")
        except BaseException:
            self.stop()
            raise
        return self

    def wait_for(self, name: str, port: int) -> None:
        for _ in range(300):
            if self.programs[name].poll() is not None:
                sys.exit(f"{name} did not start. " + ("" if self.show else f"See {self.folder / name}.log"))
            try:
                httpx.get(f"http://127.0.0.1:{port}/")
                return  # any answer will do, a 401 too
            except httpx.TransportError:
                time.sleep(0.1)
        sys.exit(f"{name} does not answer")

    def stop(self) -> None:
        for program in self.programs.values():
            if program.poll() is None:
                program.terminate()
        for program in self.programs.values():
            program.wait()

    def __exit__(self, *_) -> None:
        self.stop()
# [/stack]
