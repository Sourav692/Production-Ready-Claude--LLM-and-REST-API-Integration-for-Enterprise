# F4 code: tickets in, checked labels out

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
- `solution/`: the finished lab and the challenge (`extract.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests --ignore=tests/test_production_ready.py                      # your code. At the start: 31 failed, 10 passed, 1 skipped
    python -m pytest -q tests --ignore=tests/test_production_ready.py --target solution    # the solution: 60 passed

The tests start their own mock on a free port and set a fake key. They cannot reach the real API.

## Run against the mock

Terminal 1:

    cd starter        # or: cd solution
    python -m uvicorn mock_claude:app --port 9002

Terminal 2, macOS or Linux:

    cd starter
    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    python triage.py
    python run_tickets.py

Terminal 2, Windows PowerShell:

    cd starter
    $env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
    $env:ANTHROPIC_API_KEY="not-a-real-key"
    $env:PYTHONUTF8="1"      # prints the Hindi and Bengali tickets
    python triage.py
    python run_tickets.py

`triage.py` prints the address it sends to. Without `ANTHROPIC_BASE_URL` it is the real API, and the call is billed.

Plan what the mock does next, one event per request:

    python mock_claude.py next bad_rule refusal

Events: any status from 400 to 599, `slow`, `html`, `empty`, `spend_limit`, `refusal`,
`pause_turn`, `model_context_window_exceeded`, `schema_enforcement_failed`, `bad_rule`, `long_summary`, `invent`.

If port 9002 is taken, use another number in both terminals.

The mock picks labels by keyword and makes some mistakes on purpose. Its results say nothing about
the quality of Claude.

## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Unset both variables, then:

    python triage.py

| Setting | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Your key, from the file `.env` |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Where the SDK sends requests |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |

This code was tested only against the mock, never against the real API.


## Production-ready extension

The two additional lessons are now part of this lab. All work is local/mock-only; no paid Claude calls or real financial writes. Finish the original lab before doing the extension.

### Step 10: Schema Evolution

- Complete `starter/schema_evolution_demo.py` (numbered TODOs).
- Reference implementation: `solution/schema_evolution_demo.py`.
- Run from the F4_code root in your activated virtual environment:

    python starter/schema_evolution_demo.py
    python solution/schema_evolution_demo.py

### Step 11: Precondition

- Complete `starter/precondition_demo.py` (numbered TODOs).
- Reference implementation: `solution/precondition_demo.py`.
- Run from the F4_code root in your activated virtual environment:

    python starter/precondition_demo.py
    python solution/precondition_demo.py

### Verify

    python -m pytest -q tests/test_production_ready.py                    # check your new starter code
    python -m pytest -q tests/test_production_ready.py --target solution  # 15 production tests pass
    python -m pytest -q tests                                           # all exercises after completion
    python -m pytest -q tests --target solution                          # 75 tests pass

The new starter tests deliberately fail before the TODOs are filled. To check just the original exercises while working through earlier steps, add --ignore=tests/test_production_ready.py to the pytest command. The new scripts are standalone teaching simulations, not a change to the main ResolveDesk application.
