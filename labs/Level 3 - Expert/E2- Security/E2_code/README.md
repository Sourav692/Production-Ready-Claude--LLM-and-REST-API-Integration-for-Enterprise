# E2 code: Security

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
- `solution/`: the finished lab and the challenge (`keys_in`)
- `tests/`: the same tests check either folder. `update_tests_e2.py` is for the project step

## Test

    python -m pytest -q tests                      # your code. At the start: 63 failed, 24 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 100 passed

These tests need no server. They cannot reach a real system.

## Run without any server

All commands run in `starter` or `solution`, with the environment activated.

    python attack.py          # 15 attacks by a model that is fooled completely
    python measure_pii.py     # what the redactor finds and misses
    python scan.py .          # secrets in files
    python rotate.py          # change a secret under load

## Run against the mocks

Terminal 1, the Orders API:

    export ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=0
    python -m uvicorn orders_api:app --port 9001

Terminal 2, Claude:

    python -m uvicorn mock_claude:app --port 9002

Terminal 3. The first command prints a secret for the fourth line:

    python orders_auth.py add resolvedesk-refunds orders:read refunds:write
    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002 ANTHROPIC_API_KEY=not-a-real-key
    export ENTERPRISE_URL=http://127.0.0.1:9000
    export ORDERS_CLIENT_ID=resolvedesk-refunds ORDERS_CLIENT_SECRET=...
    python refund_tools.py cust_001 ticket_911 "Please refund INR 2,500 for ord_0241."
    python approvals.py
    python approvals.py approve apr_f9da208eb954
    python worker.py

In Windows PowerShell, write each setting like this: `$env:ORDERS_FAIL_RATE="0"`.

All names, orders and tickets are invented. The card numbers are public test numbers.
## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Then:

    unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
    python attack.py --ask

Step 7 of the lab shows the costs and what to look at. This was not run for this course.

This code was tested only against the mocks, never against the real Claude API.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Deny-by-default outbound tool destinations

Attempt an unregistered service and invalid order ID, then feed a synthetic redirect response. No external request should occur.



```bash
python starter/egress_policy_demo.py
python -m pytest -q tests/test_production_ready.py -k egress
python solution/egress_policy_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k egress
```

### Revalidate authorization at queued execution

Grant then revoke an actor before execution. Restore permission and compare duplicate execution and modified operation scope.



```bash
python starter/queued_authorization_demo.py
python -m pytest -q tests/test_production_ready.py -k queued_authorization
python solution/queued_authorization_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k queued_authorization
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production extensions are local simulations; no real service or payment is called.
