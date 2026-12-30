# I6 code: testing and tracing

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
- `solution/`: the finished lab and the challenge (`where_time_went.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 43 failed, 32 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 81 passed

These tests need no server. They cannot reach the real API.

`starter` and `solution` also have tests of their own, which belong to the product. Run them inside the folder:

    python -m pytest -q test_agent.py test_contract.py
    python break_it.py                             # do the tests notice seven bugs?

## Run against the mocks

All terminals are in the same folder, `starter` or `solution`, with the environment activated.

Terminal 1 starts the Orders API (9001), the mock of Claude (9002), the API of ResolveDesk (9003) and the worker:

    python run_all.py

To use the real Claude, sign in once and add `--real`. The first request only checks your login and is free. After that,
each ticket costs money, so set a spend limit in the Claude Console first:

    ant auth login             # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
    python run_all.py --real   # no mock of Claude. The Orders API stays local

With an OpenRouter key instead, start `openrouter.py` from the folder `openrouter` of the course in another terminal:

    python run_all.py --openrouter   # each ticket costs money here too

Terminal 2 sends a ticket and shows its trace:

    export RESOLVEDESK_KEY=dev-key
    export WEBHOOK_SECRET=whsec_bGFiLW9ubHktc2VjcmV0LW5vdC1mb3ItcmVhbC11c2U=
    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    python shop.py send ticket_701 "Please refund INR 100 for ord_0001."
    python shop.py poll evt_ticket_701
    python show_trace.py evt_ticket_701

In Windows PowerShell, write each setting on its own line, for example `$env:RESOLVEDESK_KEY="dev-key"`.

| Setting | Default | Meaning |
|---|---|---|
| `TRACE_DIR` | none, `traces` in `run_all.py` | Folder for the spans. Without it, nothing is recorded |
| `MOCK_PORT` | `9002` | Port of the mock of Claude, only for `run_all.py` |
| `MOCK_DELAY` | `0` | Seconds before each answer of the mock of Claude |
| `LEASE_SECONDS` | `120`, `20` in `run_all.py` without `--real` | How long a worker may keep a job. The work stops after three quarters of it |
| `RUN_LIVE` | none | `1` switches on `test_live.py` |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |
| `ORDERS_SANDBOX_URL`, `ORDERS_CLIENT_ID`, `ORDERS_CLIENT_SECRET` | none | For the live contract test of the Orders API |
| `SF_URL`, `SF_TOKEN` | none | For the live contract test of Salesforce |
| `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE` | `metadata_only` | `content` writes prompts and answers into the traces. Use it only with invented data |

The secrets in `run_all.py` are for this lab. They stand in a public file and protect nothing.
This code was tested only against the mocks, never against the real API or a real sandbox.
