# I3 code: reliability

Needs Python 3.11 or newer. The lab runs against local mocks and costs nothing.

## Set up

macOS or Linux:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

Windows PowerShell:

    py -3 -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt

## Folders

- `starter/`: your working files, with `TODO` lines numbered by lab step
- `solution/`: the finished lab and the challenge (`retry_budget.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 32 failed, 10 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 49 passed

The tests start the mocks and the app on free ports and set fake keys. They cannot reach the real API.

## Run against the mocks

All four terminals are in the same folder, `starter` or `solution`, with the environment activated.

Terminal 1, the mock Orders API, macOS or Linux. Create the login once:

    python orders_auth.py add resolvedesk orders:read
    export ORDERS_FAIL_RATE=0.6 ORDERS_SLOW_RATE=0
    python -m uvicorn orders_api:app --port 9001

Terminal 1, Windows PowerShell:

    python orders_auth.py add resolvedesk orders:read
    $env:ORDERS_FAIL_RATE="0.6"
    $env:ORDERS_SLOW_RATE="0"
    python -m uvicorn orders_api:app --port 9001

Terminal 2, the mock of Claude, macOS or Linux:

    export MOCK_DELAY=2 MOCK_PER_SECOND=10
    python -m uvicorn mock_claude:app --port 9002

Terminal 2, Windows PowerShell:

    $env:MOCK_DELAY="2"
    $env:MOCK_PER_SECOND="10"
    python -m uvicorn mock_claude:app --port 9002

Terminals 3 and 4, macOS or Linux (copy the secret from terminal 1):

    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    export RESOLVEDESK_KEY=dev-key
    export ORDERS_CLIENT_ID=resolvedesk
    export ORDERS_CLIENT_SECRET=...

Terminals 3 and 4, Windows PowerShell:

    $env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
    $env:ANTHROPIC_API_KEY="not-a-real-key"
    $env:RESOLVEDESK_KEY="dev-key"
    $env:ORDERS_CLIENT_ID="resolvedesk"
    $env:ORDERS_CLIENT_SECRET="..."

Then the app in terminal 3:

    python -m uvicorn app:app --port 9003

And the load in terminal 4:

    python pressure.py orders 100
    python pressure.py orders 100 --layers 2
    python pressure.py app 60

New events for `python mock_claude.py next ...`: `ramp_limit`, `input_limit`, `output_limit` and `long_wait` (a `429`
that asks for 60 seconds). Each event is used up by one request, and the SDK sends up to three.

`pressure.py` and its load are made for the mocks. Do not point it at the real API: 60 questions at once cost money
and can use up the limits of your organization.

## One request to the real Claude API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Unset `ANTHROPIC_BASE_URL` and `ANTHROPIC_API_KEY`, then:

    python limits_now.py

| Setting | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Your key, from the file `.env` |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Where the SDK sends requests |
| `ORDERS_CLIENT_ID`, `ORDERS_CLIENT_SECRET` | none, required | The login at the Orders API |
| `ORDERS_FAIL_RATE` | `0.2` | Share of requests that the Orders API fails |
| `ORDERS_SLOW_RATE` | `0.05` | Share of requests that take 10 seconds |
| `MOCK_DELAY` | `0` | Seconds before each answer of the mock of Claude |
| `MOCK_PER_SECOND` | `0`, no limit | Requests per second that the mock of Claude allows |
| `RESOLVEDESK_KEY` | none, required | The key of our own app |
| `RESOLVEDESK_URL` | `http://127.0.0.1:9003` | Where `pressure.py` finds the app |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |

This code was tested only against the mocks, never against the real API.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Circuit breaker with a single half-open probe

Inject two failures, reject calls during cooldown, then admit a single probe. Change probe success to failure and inspect the new cooldown.



```bash
python starter/circuit_breaker_demo.py
python -m pytest -q tests/test_production_ready.py -k breaker
python solution/circuit_breaker_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k breaker
```

### Atomic request and token quota admission

Run the rejected oversized call between two valid calls; verify it did not consume quota. Try concurrent admissions.



```bash
python starter/quota_admission_demo.py
python -m pytest -q tests/test_production_ready.py -k quota
python solution/quota_admission_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k quota
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production demos are local simulations; no real service or payment is called.
