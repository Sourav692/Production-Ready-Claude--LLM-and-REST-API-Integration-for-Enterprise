# I2 code: external REST APIs and idempotency

Needs Python 3.11 or newer. The lab runs against local mocks and costs nothing. No real money moves anywhere.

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
- `solution/`: the finished lab and the challenge (`pay_once.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 40 failed, 27 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 76 passed

The tests start the mock of Claude and the mock Orders API on free ports and set fake keys.
They cannot reach the real API. One test starts `refund_job.py` as a process and kills it.

## Run against the mocks

All terminals are in the same folder, `starter` or `solution`.

Terminal 1, the mock of Claude:

    python -m uvicorn mock_claude:app --port 9002

Terminal 2, the mock Orders API, macOS or Linux. Create the login once:

    python orders_auth.py add resolvedesk-refunds orders:read refunds:write
    export ORDERS_LOSE_REFUNDS=1 ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=0
    python -m uvicorn orders_api:app --port 9001

Terminal 2, Windows PowerShell:

    python orders_auth.py add resolvedesk-refunds orders:read refunds:write
    $env:ORDERS_LOSE_REFUNDS="1"
    $env:ORDERS_FAIL_RATE="0"
    $env:ORDERS_SLOW_RATE="0"
    python -m uvicorn orders_api:app --port 9001

Terminal 3, macOS or Linux (copy the two ORDERS values from terminal 2):

    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    export ORDERS_CLIENT_ID=resolvedesk-refunds
    export ORDERS_CLIENT_SECRET=...

Terminal 3, Windows PowerShell:

    $env:ANTHROPIC_BASE_URL="http://127.0.0.1:9002"
    $env:ANTHROPIC_API_KEY="not-a-real-key"
    $env:ORDERS_CLIENT_ID="resolvedesk-refunds"
    $env:ORDERS_CLIENT_SECRET="..."

Then, in terminal 3:

    python refund_job.py ticket_501 ord_0001 100
    python refund_job.py show ord_0001
    python refund_tools.py cust_001 ticket_601 "Please refund INR 100 for ord_0021."

Options of `refund_tools.py`: `--log` shows the log lines, `--attempts 1` allows only one request to the Orders API.

With `ORDERS_LOSE_REFUNDS=1`, the Orders API pays every refund, but it sends every second answer 10 seconds late,
starting with the first. The client waits 5 seconds. A restart of the server starts the count again. The refunds
stay in `orders.db`. Delete the file to start from the beginning. Then create the login again.

The mock of Claude looks an order up and then asks for the refund. New events for `python mock_claude.py next ...`:
`refund_twice` (the same refund twice in one turn) and `other_amount` (10 rupees more). Each event is used up by one
request, also by the lookup that comes first. The mock has no judgment. How the real Claude reacts has to be tested
with the real Claude.

If port 9002 is taken, use another number, and change `ANTHROPIC_BASE_URL` to match.

## Run against the real Claude API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Unset `ANTHROPIC_BASE_URL` and `ANTHROPIC_API_KEY`, then:

    python refund_tools.py cust_001 ticket_801 "The box of ord_0181 was damaged. I would like INR 100 back." --log

The refund still goes to the mock Orders API on your computer.

| Setting | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Your key, from the file `.env` |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Where the SDK sends requests |
| `ORDERS_CLIENT_ID`, `ORDERS_CLIENT_SECRET` | none, required | The login at the Orders API |
| `ORDERS_URL` | `http://127.0.0.1:9001` | The Orders API, for `refund_job.py` only |
| `ORDERS_LOSE_REFUNDS` | off | `1`: the Orders API loses every second answer to a refund |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |

This code was tested only against the mocks, never against the real API.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Idempotency retention: keep business-intent tombstones

Complete start and run the expired-window scenario. Try a reused intent with a different amount and same intent under another owner. In the existing refund client, identify where business intent must be recorded before a call. Explain why the tombstone and vendor key retention are separate.



```bash
python starter/idempotency_retention_demo.py
python -m pytest -q tests/test_production_ready.py -k idempotency_retention
python solution/idempotency_retention_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k idempotency_retention
```

### Transactional outbox and duplicate-safe downstream consumers

Complete both TODOs. Crash before the outbox insert and confirm neither row is committed. Lose acknowledgement after receiver commit, retry the event and verify one notification. Sketch an outbox for an approved refund status event, not the refund itself.



```bash
python starter/transactional_outbox_demo.py
python -m pytest -q tests/test_production_ready.py -k transactional_outbox
python solution/transactional_outbox_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k transactional_outbox
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production demos are local simulations; no real service or payment is called.
