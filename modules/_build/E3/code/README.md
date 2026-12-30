# E3 code: Multi-tenancy, audit and data residency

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
- `solution/`: the finished lab and the challenge (`share.py`)
- `tests/`: the same tests check either folder. `update_tests_e3.py` is for the project step
- `cross_tenant.yml`: a workflow for GitHub Actions. Copy it to `.github/workflows/` in the project

## Test

    python -m pytest -q tests                      # your code. At the start: 47 failed, 30 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 81 passed

These tests need no server. They cannot reach a real system.

## Run without any server

All commands run in `starter` or `solution`, with the environment activated.

    python leaks.py           # 10 doors between two shops. Exit code 1 if one is open
    python spend.py 2026-12   # the cost of a month for each shop
    python audit.py check     # has somebody changed the audit log?

`rls.sql` shows row-level security in PostgreSQL. It needs an empty test database, and the lab does not use it.

## Run against the mocks

Terminal 1, the Orders API:

    export ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=0
    python -m uvicorn orders_api:app --port 9001

Terminal 2, Claude:

    python -m uvicorn mock_claude:app --port 9002

Terminal 3. The first two commands print one secret each, for the settings below:

    python orders_auth.py add resolvedesk-refunds orders:read refunds:write
    python orders_auth.py add resolvedesk-refunds@second_shop orders:read refunds:write
    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002 ANTHROPIC_API_KEY=not-a-real-key
    export ENTERPRISE_URL=http://127.0.0.1:9000
    export ORDERS_CLIENT_ID=resolvedesk-refunds ORDERS_CLIENT_SECRET=...
    export SECOND_SHOP_ORDERS_CLIENT_ID=resolvedesk-refunds@second_shop SECOND_SHOP_ORDERS_CLIENT_SECRET=...
    python order_tools.py cust_001 "How much was ord_0001?"
    TENANT=second_shop python order_tools.py cust_001 "How much was ord_0001?"

In Windows PowerShell, write each setting like this: `$env:ORDERS_FAIL_RATE="0"`. For the last command, use
`$env:TENANT="second_shop"` first and `Remove-Item Env:TENANT` afterwards.

All names, shops, orders and tickets are invented.
## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. The Orders API must run. Then:

    unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
    python order_tools.py cust_001 "How much was ord_0001?"
    TENANT=second_shop python order_tools.py cust_001 "How much was ord_0001?"
    python spend.py

Step 7 of the lab shows the costs and what to look at. This was run once on 30 December 2026.

The other programs were tested only against the mocks.
