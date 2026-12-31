# I8 code: SOAP and files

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
- `solution/`: the finished lab and the challenge (`gentle`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 71 failed, 110 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 186 passed

These tests need no server. They cannot reach a real system.

## Run against the mocks

All terminals are in the same folder, `starter` or `solution`, with the environment activated.

    python -m uvicorn mock_enterprise:app --port 9000    # terminal 1: the warehouse and four other systems
    python -m uvicorn mock_claude:app --port 9002        # terminal 2: Claude

Terminal 3:

    export ENTERPRISE_URL=http://127.0.0.1:9000
    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    python warehouse.py SKU-1
    python make_payments.py
    python payments.py load inbox
    python legacy_tools.py cust_001 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"

In Windows PowerShell, write each setting like this: `$env:ENTERPRISE_URL="http://127.0.0.1:9000"`.

| Setting | Default | Meaning |
|---|---|---|
| `ENTERPRISE_URL` | none | Connects the warehouse and the four systems of I7 to the mock, with the logins of the lab |
| `WAREHOUSE_URL`, `WAREHOUSE_USER`, `WAREHOUSE_SECRET` | none | A real warehouse: address, user and password |
| `PAYMENTS_DB` | `payments.db` | The database for the payment files |

The worker (`worker.py`) also needs the Orders API, the app and the shop. The project step of the module shows all terminals.

The logins of the mock, such as `warehouse-user` with `lab-only`, stand in a public file and protect nothing.
All names, orders and payments are invented.
## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Leave `ENTERPRISE_URL` set. Then:

    unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
    python legacy_tools.py cust_001 "Is SKU-1 in stock, and has my payment for ord_0001 arrived?"

Step 8 of the lab shows the costs and what to look at. This was run once on 30 December 2026.

The SOAP service, the bank and the SFTP server were always mocks.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Versioned batch manifest and atomic snapshot publication

Change a byte, count or total; attempt an older snapshot. Verify the previous snapshot survives.



```bash
python starter/batch_manifest_demo.py
python -m pytest -q tests/test_production_ready.py -k batch_manifest
python solution/batch_manifest_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k batch_manifest
```

### Strict SOAP namespace, correlation and missing-value binding

Change the namespace and correlation, then compare nil with zero. Verify malformed or unexpected responses fail.



```bash
python starter/soap_binding_demo.py
python -m pytest -q tests/test_production_ready.py -k soap_binding
python solution/soap_binding_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k soap_binding
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production demos are local simulations; no real service or payment is called.
