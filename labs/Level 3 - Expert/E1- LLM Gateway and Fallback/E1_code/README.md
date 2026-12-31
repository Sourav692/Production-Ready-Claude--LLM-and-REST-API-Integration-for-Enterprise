# E1 code: LLM gateway and fallback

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
- `solution/`: the finished lab and the challenge (`RateBreaker`)
- `tests/`: the same tests check either folder. `update_old_tests.py` is for the project step

## Test

    python -m pytest -q tests                      # your code. At the start: 65 failed, 36 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 108 passed

These tests need no server. They cannot reach a real system.

## Run against the mocks

All terminals are in the same folder, `starter` or `solution`, with the environment activated.

    python -m uvicorn mock_claude:app --port 9002    # terminal 1: Claude
    python -m uvicorn mock_ollama:app --port 9005    # terminal 2: Ollama

Terminal 3:

    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    export OLLAMA_URL=http://127.0.0.1:9005
    python mock_claude.py down claude-sonnet-5-6
    python triage.py "Order ord_0001 was charged twice."
    python spend.py
    python mock_claude.py down
    python drill.py

In Windows PowerShell, write each setting like this: `$env:OLLAMA_URL="http://127.0.0.1:9005"`.

| Setting | Default | Meaning |
|---|---|---|
| `TENANT` | `demo_shop` | The shop that this program works for. See `tenants.py` |
| `SPEND_DB` | `spend.db` | The ledger. The app and the worker must use the same file |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | The address of Ollama |
| `OLLAMA_MODEL` | `gemma4:e2b` | The local model. Names that end in `cloud` are refused |

All names, orders and tickets are invented.
## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Then:

    unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
    python triage.py "Order ord_0001 was charged twice."
    python spend.py

Step 8 of the lab shows the costs and what to look at. This was run once on 30 December 2026.

The fallback was tested only against the mocks, never with a real Ollama.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Provider bulkheads and protected fallback capacity

Occupy primary capacity, attempt a second primary call and verify fallback capacity is independent. Raise an exception inside a slot, then acquire it again.



```bash
python starter/gateway_bulkhead_demo.py
python -m pytest -q tests/test_production_ready.py -k bulkhead
python solution/gateway_bulkhead_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k bulkhead
```

### Reconcile unknown provider spend without double charging

Reserve 80 and attempt another 30; settle the first request for 50 and retry. Replay the statement with a modified amount and observe the rejection.



```bash
python starter/spend_reconciliation_demo.py
python -m pytest -q tests/test_production_ready.py -k reconciliation
python solution/spend_reconciliation_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k reconciliation
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production extensions are local simulations; no real service or payment is called.
