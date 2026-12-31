# F1 code: the mock Orders API

Needs Python 3.11 or newer. It makes no Claude calls and costs nothing.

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
- `solution/`: the finished lab and the challenge
- `tests/`: the same tests check either folder

`crm_client.py` is the unchanged file from the course archive. One test uses it to
prove that this API fits module I2.

## Test

    python -m pytest -q tests --ignore=tests/test_production_ready.py                      # your code. At the start: 24 failed, 7 passed, 3 skipped
    python -m pytest -q tests --ignore=tests/test_production_ready.py --target solution    # the solution: 34 passed

## Run

    cd starter        # or: cd solution
    python -m uvicorn orders_api:app --port 9001
    python read_all.py        # in a second terminal

| Setting | Default | Meaning |
|---|---|---|
| `ORDERS_FAIL_RATE` | 0.20 | Share of requests that get 503 before any work |
| `ORDERS_SLOW_RATE` | 0.05 | Share of requests delayed after the work |
| `ORDERS_SLOW_SECONDS` | 10 | Length of that delay |
| `ORDERS_DB` | orders.db | SQLite file. Delete it to reset the data |

The API has no login until module F2. Keep it on 127.0.0.1, which is uvicorn's default.


## Production-ready extension

The two additional lessons are now part of this lab. All work is local/mock-only; no paid Claude calls or real financial writes. Finish the original lab before doing the extension.

### Step 9: Deadline Retry

- Complete `starter/deadline_retry_demo.py` (numbered TODOs).
- Reference implementation: `solution/deadline_retry_demo.py`.
- Run from the F1_code root in your activated virtual environment:

    python starter/deadline_retry_demo.py
    python solution/deadline_retry_demo.py

### Step 10: Durable Sync

- Complete `starter/durable_sync_demo.py` (numbered TODOs).
- Reference implementation: `solution/durable_sync_demo.py`.
- Run from the F1_code root in your activated virtual environment:

    python starter/durable_sync_demo.py
    python solution/durable_sync_demo.py

### Verify

    python -m pytest -q tests/test_production_ready.py                    # check your new starter code
    python -m pytest -q tests/test_production_ready.py --target solution  # 8 production tests pass
    python -m pytest -q tests                                           # all exercises after completion
    python -m pytest -q tests --target solution                          # 42 tests pass

The new starter tests deliberately fail before the TODOs are filled. To check just the original exercises while working through earlier steps, add --ignore=tests/test_production_ready.py to the pytest command. The new scripts are standalone teaching simulations, not a change to the main ResolveDesk application.
