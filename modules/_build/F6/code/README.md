# F6 code: receipts as images and PDFs, and Project v1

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
- `solution/`: the finished lab and the challenge (`pick_pages.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 70 failed, 36 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 113 passed

The tests start the mock of Claude, the mock Orders API and the app on free ports and set fake keys.
They cannot reach the real API.

## Run against the mocks

All terminals are in the same folder, `starter` or `solution`. First draw the receipts:

    python make_receipts.py

Terminal 1, the mock of Claude:

    python -m uvicorn mock_claude:app --port 9002

Terminal 2, the mock Orders API. Register ResolveDesk once, then start it:

    python orders_auth.py add resolvedesk orders:read
    python -m uvicorn orders_api:app --port 9001

Terminals 3 and 4, macOS or Linux (copy the two ORDERS values from terminal 2):

    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    export RESOLVEDESK_KEY=dev-key
    export ORDERS_CLIENT_ID=resolvedesk
    export ORDERS_CLIENT_SECRET=...

Terminals 3 and 4, Windows PowerShell:

    $env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
    $env:ANTHROPIC_API_KEY="not-a-real-key"
    $env:RESOLVEDESK_KEY="dev-key"
    $env:ORDERS_CLIENT_ID="resolvedesk"
    $env:ORDERS_CLIENT_SECRET="..."

Terminal 3:

    python -m uvicorn app:app --port 9003

Terminal 4:

    python receipt.py receipts/01_sharp.png cust_001
    python shrink.py
    python try_v1.py

The app prints the address it sends to. Without `ANTHROPIC_BASE_URL` it is the real API, and every call is billed.

The mock Orders API answers one request in five with `503` and one in twenty after 10 seconds, on purpose.
`ORDERS_FAIL_RATE=0` and `ORDERS_SLOW_RATE=0` switch that off.

Plan what the mock of Claude does next: `python mock_claude.py next misread`. New event: `misread`, one wrong
digit in the total. The events from F3 to F5 still work.

The mock cannot read letters. It reads the bars at the bottom of the receipts from `make_receipts.py`.
Its results say nothing about how well Claude reads your photos.

If port 9002 is taken, use another number, and change `ANTHROPIC_BASE_URL` to match. The app looks for the
Orders API on port 9001 only.

## Run against the real API (optional, billed)

Unset `ANTHROPIC_BASE_URL` and `ANTHROPIC_API_KEY` first, then:

    ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
    python shrink.py

| Setting | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Your credential, if you do not sign in with `ant` |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Where the SDK sends requests |
| `RESOLVEDESK_KEY` | none, required | The secret that callers of the app must send |
| `RESOLVEDESK_URL` | `http://127.0.0.1:9003` | Where `try_v1.py` finds the app |
| `ORDERS_CLIENT_ID`, `ORDERS_CLIENT_SECRET` | none, required | The login of ResolveDesk at the Orders API |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |

This code was tested only against the mocks, never against the real API.
