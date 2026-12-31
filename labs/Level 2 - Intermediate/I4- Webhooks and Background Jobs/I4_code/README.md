# I4 code: webhooks and background jobs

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
- `solution/`: the finished lab and the challenge (`ticket_state.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 59 failed, 15 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 83 passed

The tests start the mocks and the app on free ports and set fake keys. They cannot reach the real API.

## Run against the mocks

All terminals are in the same folder, `starter` or `solution`, with the environment activated. The app and the worker
share the file `jobs.db` in it.

Orders API, macOS or Linux. Create the two logins once and copy the secrets:

    python orders_auth.py add resolvedesk orders:read
    python orders_auth.py add resolvedesk-refunds orders:read refunds:write
    export ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=0
    python -m uvicorn orders_api:app --port 9001

Mock of Claude:

    python -m uvicorn mock_claude:app --port 9002

App (`python shop.py secret` makes a secret):

    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002 ANTHROPIC_API_KEY=not-a-real-key
    export RESOLVEDESK_KEY=dev-key WEBHOOK_SECRET=whsec_...
    export ORDERS_CLIENT_ID=resolvedesk ORDERS_CLIENT_SECRET=...
    python -m uvicorn app:app --port 9003

Worker:

    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002 ANTHROPIC_API_KEY=not-a-real-key
    export ORDERS_CLIENT_ID=resolvedesk-refunds ORDERS_CLIENT_SECRET=...
    export LEASE_SECONDS=20 RETRY_SECONDS=1
    export CALLBACK_URL=http://127.0.0.1:9004/callbacks CALLBACK_SECRET=whsec_...
    python worker.py

Receiver of callbacks, with the same `CALLBACK_SECRET`:

    export CALLBACK_SECRET=whsec_... SHOP_PLAN="refuse lose"
    python -m uvicorn shop:app --port 9004

Shop, with the same `RESOLVEDESK_KEY` and `WEBHOOK_SECRET` as the app:

    export RESOLVEDESK_KEY=dev-key WEBHOOK_SECRET=whsec_...
    python shop.py send ticket_701 "Please refund INR 100 for ord_0001." --times 5
    python shop.py poll evt_ticket_701
    python jobs.py

In Windows PowerShell, write each setting on its own line, for example `$env:RESOLVEDESK_KEY="dev-key"`.

| Setting | Default | Meaning |
|---|---|---|
| `WEBHOOK_SECRET` | none, required by the app | Shared with the shop that sends tickets |
| `CALLBACK_URL` | none: no callbacks | Where the worker sends results. `https`, or `http://127.0.0.1` |
| `CALLBACK_SECRET` | none, required with `CALLBACK_URL` | Signs the callbacks |
| `JOBS_DB` | `jobs.db` | The queue |
| `LEASE_SECONDS` | `120` | How long a worker owns a job. The work gets 75 percent of it |
| `RETRY_SECONDS` | `60` | The first wait after a failure. It doubles each time |
| `ANTHROPIC_API_KEY` | none | Your key, from the file `.env` |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Where the SDK sends requests |
| `ORDERS_CLIENT_ID`, `ORDERS_CLIENT_SECRET` | none, required | The login at the Orders API |
| `ORDERS_FAIL_RATE`, `ORDERS_SLOW_RATE` | `0.2`, `0.05` | Share of requests that fail or take 10 seconds |
| `MOCK_DELAY` | `0` | Seconds before each answer of the mock of Claude |
| `RESOLVEDESK_KEY` | none, required | The key of our own app |
| `RESOLVEDESK_URL` | `http://127.0.0.1:9003` | Where `shop.py` finds the app |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |

## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Do this in the terminals of the app and the worker. Then:

    unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
    python -m uvicorn app:app --port 9003   # in the terminal of the app
    python worker.py                        # in the terminal of the worker
    python shop.py send ticket_802 "The box of ord_0001 was damaged. Please refund INR 100."   # in the terminal of the shop

Step 7 of the lab shows the costs and what to look at. This was run once on 30 December 2026.

Everything else was tested only against the mocks, never with a real sender of webhooks.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Worker lease heartbeat and fencing

Simulate a stalled worker, take over after its heartbeat expires, then submit both results.



```bash
python starter/lease_fencing_demo.py
python -m pytest -q tests/test_production_ready.py -k lease
python solution/lease_fencing_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k lease
```

### Controlled dead-letter queue redrive

Change approved or authorized to false, then set the reason to unknown. Verify no enqueue decision.



```bash
python starter/dlq_redrive_demo.py
python -m pytest -q tests/test_production_ready.py -k redrive
python solution/dlq_redrive_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k redrive
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production demos are local simulations; no real service or payment is called.
