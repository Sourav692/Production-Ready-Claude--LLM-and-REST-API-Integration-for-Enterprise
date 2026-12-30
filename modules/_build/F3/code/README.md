# F3 code: one careful call to Claude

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
- `solution/`: the finished lab and the challenge (`budget.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 23 failed, 14 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 45 passed

The tests start their own mock on a free port and set a fake key. They cannot reach the real API.

## Run against the mock

Terminal 1:

    cd starter        # or: cd solution
    python -m uvicorn mock_claude:app --port 9002

Terminal 2, macOS or Linux:

    cd starter
    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    python first_call.py
    python chat.py

Terminal 2, Windows PowerShell:

    cd starter
    $env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
    $env:ANTHROPIC_API_KEY="not-a-real-key"
    python first_call.py
    python chat.py

`first_call.py` prints the address it sends to. Without `ANTHROPIC_BASE_URL` it is the real API, and the call is billed.

Plan what the mock does next, one event per request:

    python mock_claude.py next 529 529 refusal

Events: any status from 400 to 599, `slow`, `html`, `empty`, `spend_limit`, `refusal`,
`pause_turn`, `model_context_window_exceeded`.

## Run against the real API (optional, billed)

Unset both variables first, then:

    ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
    python first_call.py --effort low

| Setting | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Your credential, if you do not sign in with `ant` |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Where the SDK sends requests |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |

This code was tested only against the mock, never against the real API.
