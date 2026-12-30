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
