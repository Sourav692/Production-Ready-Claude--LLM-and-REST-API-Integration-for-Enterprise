# I5 code: context and prompt caching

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
- `solution/`: the finished lab and the challenge (`why_miss.py`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 40 failed, 21 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 77 passed

The tests start the mocks on free ports and set fake keys. They cannot reach the real API.

## Run against the mocks

All terminals are in the same folder, `starter` or `solution`, with the environment activated.

Mock of Claude, with half a second for each answer:

    export MOCK_DELAY=0.5
    python -m uvicorn mock_claude:app --port 9002

Your scripts:

    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002 ANTHROPIC_API_KEY=not-a-real-key
    python cache_lab.py --cache none
    python cache_lab.py
    python mock_claude.py forget
    python policy.py "Can I approve INR 1,400?"
    python long_chat.py --limit 5000

Orders API, needed only for `order_tools.py`. Create the login once and copy the secret:

    python orders_auth.py add resolvedesk orders:read
    export ORDERS_FAIL_RATE=0 ORDERS_SLOW_RATE=0
    python -m uvicorn orders_api:app --port 9001

Then, in the terminal with your scripts:

    export ORDERS_CLIENT_ID=resolvedesk ORDERS_CLIENT_SECRET=...
    python order_tools.py cust_001 "Which was more expensive, ord_0001 or ord_0021?" --log

In Windows PowerShell, write each setting on its own line, for example `$env:MOCK_DELAY="0.5"`.

| Setting | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Your key, from the file `.env` |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Where the SDK sends requests |
| `CLAUDE_MODEL` | `claude-sonnet-5-6` | The model |
| `MOCK_DELAY` | `0` | Seconds before each answer of the mock of Claude |
| `MOCK_CACHE_SECONDS` | `300` | How long the mock keeps a cache entry |
| `ORDERS_CLIENT_ID`, `ORDERS_CLIENT_SECRET` | none, required for `order_tools.py` | The login at the Orders API |
| `ORDERS_FAIL_RATE`, `ORDERS_SLOW_RATE` | `0.2`, `0.05` | Share of requests that fail or take 10 seconds |

The mock counts one token for four characters. The real API counts in another way, and your numbers will differ there.
## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Then:

    unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
    python cache_lab.py --calls 5

Step 7 of the lab shows the costs and what to look at. This was run once on 30 December 2026.

The other programs were tested only against the mocks.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Hard context packing with intact conversation groups

Set the latest group to 60 tokens, then shrink it to 15; check the failure and successful packing.



```bash
python starter/context_budget_demo.py
python -m pytest -q tests/test_production_ready.py -k context_pack
python solution/context_budget_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k context_pack
```

### Cache rollout with cost and quality gates

Run cheaper candidate with a failure; then restore quality and observe promotion.



```bash
python starter/cache_canary_demo.py
python -m pytest -q tests/test_production_ready.py -k cache_gate
python solution/cache_canary_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k cache_gate
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production demos are local simulations; no real service or payment is called.
