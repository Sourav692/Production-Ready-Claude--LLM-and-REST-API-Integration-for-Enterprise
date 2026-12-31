# E5 code: Batch, MCP and the Agent SDK

Needs Python 3.11 or newer. The lab runs against mocks and costs nothing.
`claude-agent-sdk` contains the Claude Code program and needs more than 300 MB on the disk.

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
- `solution/`: the finished lab and the challenge (`pins.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 51 failed, 48 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 107 passed

## Run

In one terminal, in `solution/`, or in `starter/` when you have finished:

    export MCP_KEY=lab-only-0123456789-0123456789-0123
    python serve_lab.py

In a second terminal, in the same folder:

    export MCP_KEY=lab-only-0123456789-0123456789-0123
    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    export MCP_TOKEN=$(python orders_mcp.py token cust_001)
    python make_old_tickets.py
    python batch.py send old_tickets.jsonl
    python batch.py collect
    python mcp_tools.py "Where is ord_0001?"
    python agent_sdk_demo.py "Where is ord_0001?"
    python snoop.py locked
    python compare.py
    python pins.py

In Windows PowerShell, use `$env:NAME="value"` instead of `export`, and `$env:MCP_TOKEN = python orders_mcp.py token cust_001`.

The keys here protect nothing, since they stand in a public file. Never use them outside the lab.
## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Leave `serve_lab.py` running. Then:

    unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
    mv batch.db batch-mock.db
    python mcp_tools.py "Where is ord_0001?"
    python agent_sdk_demo.py "Where is ord_0001?"
    python make_old_tickets.py
    head -3 old_tickets.jsonl > three.jsonl
    python batch.py send three.jsonl
    python batch.py collect

Step 7 of the lab shows the costs and what to look at. This was run once on 30 December 2026.

The other programs were tested only against the mock.

All names, shops, orders and tickets are invented.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Durable batch result inbox and conflict quarantine

Interrupt after one item, replay that item and attempt a conflicting payload. Complete with an expired result and verify no IDs are missing.



```bash
python starter/batch_result_inbox_demo.py
python -m pytest -q tests/test_production_ready.py -k batch_inbox
python solution/batch_result_inbox_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k batch_inbox
```

### MCP invocation fence after tool discovery

Discover generation 1, run a read, deploy generation 2 and reuse the stale grant. Try a wrong audience and cross-tenant request.



```bash
python starter/mcp_invocation_demo.py
python -m pytest -q tests/test_production_ready.py -k mcp_invocation
python solution/mcp_invocation_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k mcp_invocation
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production extensions are local simulations; no real service or payment is called.
