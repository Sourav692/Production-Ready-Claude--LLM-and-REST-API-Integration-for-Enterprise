# I1 code: the tool calling loop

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
- `solution/`: the finished lab and the challenge (`runner_agent.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 56 failed, 16 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 82 passed

The tests start the mock of Claude, the mock Orders API and the app on free ports and set fake keys.
They cannot reach the real API.

## Run against the mocks

All terminals are in the same folder, `starter` or `solution`.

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

    python order_tools.py cust_001 "Which was more expensive, ord_0001 or ord_0021?"
    python order_tools.py cust_001 "Where is my order ord_9999?" --log

Options of `order_tools.py`: `--log` shows the log lines, `--one-by-one` forbids parallel calls, `--max-turns 30`
changes the limit for turns.

The app and `--log` print the address they send to. Without `ANTHROPIC_BASE_URL` it is the real API, and every call is billed.

The mock Orders API answers one request in five with `503` and one in twenty after 10 seconds, on purpose.
`ORDERS_FAIL_RATE=0` and `ORDERS_SLOW_RATE=0` switch that off.

Plan what the mock of Claude does next: `python mock_claude.py next wrong_tool`. New events: `wrong_tool` (guesses an
order ID), `unknown_tool`, `bad_input`, `loop` (the same call), `wander` (always a new call), and `cut_off_call`.
Each event is used up by one request. `python mock_claude.py next` empties the list. The events from F3 to F6 still work.

The mock has no judgment and never reads your tool descriptions. It invents an answer or repeats a call if an error
text says nothing useful. How the real Claude reacts has to be tested with the real Claude.

If port 9002 is taken, use another number, and change `ANTHROPIC_BASE_URL` to match. The app looks for the
Orders API on port 9001 only.

## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Unset `ANTHROPIC_BASE_URL` and `ANTHROPIC_API_KEY`, then:

    python order_tools.py cust_001 "Where is my last order?"

| Setting | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Your key, from the file `.env` |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Where the SDK sends requests |
| `RESOLVEDESK_KEY` | none, required | The secret that callers of the app must send |
| `ORDERS_CLIENT_ID`, `ORDERS_CLIENT_SECRET` | none, required | The login of ResolveDesk at the Orders API |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |

This code was tested only against the mocks, never against the real API.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Tool-call batch integrity and result correlation

Complete dispatch. Try duplicate IDs and an incomplete turn and confirm that the handler was never called. Then return one successful and one failed result and inspect their IDs. In agent.py locate the boundary between parsing the assistant message and executing tools. Do not change the existing tool loop until the tests pass.



```bash
python starter/tool_batch_demo.py
python -m pytest -q tests/test_production_ready.py -k tool_batch
python solution/tool_batch_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k tool_batch
```

### Detecting tool loops that make no meaningful progress

Complete observe and run the test with reordered JSON fields and different tool-use IDs. Show that the same read stops after its allowed repetitions. Advance the trusted workflow version and verify it can run again. Explain how polling differs from a repeated no-progress call.



```bash
python starter/tool_progress_demo.py
python -m pytest -q tests/test_production_ready.py -k tool_progress
python solution/tool_progress_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k tool_progress
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production demos are local simulations; no real service or payment is called.
