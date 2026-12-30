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
This code was tested only against the mocks, never against a real SOAP service, bank, SFTP server or Claude.
