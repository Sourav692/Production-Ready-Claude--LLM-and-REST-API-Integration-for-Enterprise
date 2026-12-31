# F5 code: triage and streamed replies over HTTP

Needs Python 3.11 or newer. The lab runs against a local mock and costs nothing.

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
- `solution/`: the finished lab and the challenge (`limit.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests --ignore=tests/test_production_ready.py                      # your code. At the start: 49 failed, 7 passed, 1 skipped
    python -m pytest -q tests --ignore=tests/test_production_ready.py --target solution    # the solution: 62 passed

The tests start the mock and the app on free ports and set fake keys. They cannot reach the real API.

## Run against the mock

Terminal 1:

    cd starter        # or: cd solution
    python -m uvicorn mock_claude:app --port 9002

Terminals 2 and 3, macOS or Linux:

    cd starter
    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    export RESOLVEDESK_KEY=dev-key

Terminals 2 and 3, Windows PowerShell:

    cd starter
    $env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
    $env:ANTHROPIC_API_KEY="not-a-real-key"
    $env:RESOLVEDESK_KEY="dev-key"

Terminal 2:

    python -m uvicorn app:app --port 9003

Terminal 3:

    python stream_client.py
    python load.py

The app prints the address it sends to. Without `ANTHROPIC_BASE_URL` it is the real API, and every call is billed.

Plan what the mock does next, one event per request:

    python mock_claude.py next drop

Events: any status from 400 to 599, `slow`, `html`, `empty`, `spend_limit`, `refusal`,
`pause_turn`, `model_context_window_exceeded`, `schema_enforcement_failed`, `bad_rule`, `long_summary`, `invent`.
Only for streams: `drop`, `silent_end`, `stall`, `error_midway`.

If port 9002 is taken, use another number, and change `ANTHROPIC_BASE_URL` to match.
For the app on another port, set `RESOLVEDESK_URL`.

The mock picks labels by keyword and makes some mistakes on purpose. Its results say nothing about
the quality of Claude.

## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Unset both variables, then:

    python -m uvicorn app:app --port 9003

| Setting | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Your key, from the file `.env` |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Where the SDK sends requests |
| `RESOLVEDESK_KEY` | none, required | The secret that callers of the app must send |
| `RESOLVEDESK_URL` | `http://127.0.0.1:9003` | Where `stream_client.py` and `load.py` find the app |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |

This code was tested only against the mock, never against the real API.


## Production-ready extension

Finish the original lab first. The two new exercises use local simulations only, no paid calls or real customer data. Both are included in starter/, solution/ and tests/.

### Step 9. Reconnectable streams: sequence IDs, replay and terminal state

Complete `starter/stream_replay_demo.py` (numbered TODOs). From the F5_code root:

    python starter/stream_replay_demo.py
    python -m pytest -q tests/test_production_ready.py -k stream_replay
    python solution/stream_replay_demo.py

### Step 10. Graceful draining, readiness and cancellation-safe deployment

Complete `starter/graceful_drain_demo.py` (numbered TODOs). From the F5_code root:

    python starter/graceful_drain_demo.py
    python -m pytest -q tests/test_production_ready.py -k graceful_drain
    python solution/graceful_drain_demo.py

### Verify all exercises

    python -m pytest -q tests/test_production_ready.py --target solution  # 7 passed
    python -m pytest -q tests                        # your code after all TODOs
    python -m pytest -q tests --target solution      # 69 passed

While following the original lab, exclude tests/test_production_ready.py to reproduce the original counts. New starter tests intentionally fail until the TODOs are complete. These teaching simulations do not change the main ResolveDesk application.
