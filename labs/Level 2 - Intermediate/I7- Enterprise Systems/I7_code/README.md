# I7 code: Salesforce, ServiceNow, Jira and SAP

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
- `solution/`: the finished lab and the challenge (`helpdesk`)
- `tests/`: the same tests check either folder

## Test

    python -m pytest -q tests                      # your code. At the start: 48 failed, 78 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 135 passed

These tests need no server. They cannot reach a real system.

## Run against the mocks

All terminals are in the same folder, `starter` or `solution`, with the environment activated.

    python -m uvicorn mock_enterprise:app --port 9000    # terminal 1: all enterprise systems
    python -m uvicorn mock_claude:app --port 9002        # terminal 2: Claude

Terminal 3:

    export ENTERPRISE_URL=http://127.0.0.1:9000
    export ANTHROPIC_BASE_URL=http://127.0.0.1:9002
    export ANTHROPIC_API_KEY=not-a-real-key
    python enterprise.py servicenow cust_001
    python case_tools.py cust_001 "What is still open for me?"

In Windows PowerShell, write each setting like this: `$env:ENTERPRISE_URL="http://127.0.0.1:9000"`.

| Setting | Default | Meaning |
|---|---|---|
| `ENTERPRISE_URL` | none | Connects all systems to the mock, with the logins of the lab |
| `SF_URL`, `SF_USER`, `SF_SECRET` | none | Salesforce: address, client ID and client secret |
| `SNOW_URL`, `SNOW_USER`, `SNOW_SECRET` | none | ServiceNow: address, user and password |
| `JIRA_URL`, `JIRA_USER`, `JIRA_SECRET` | none | Jira: address, e-mail and API token |
| `SAP_URL`, `SAP_USER`, `SAP_SECRET` | none | SAP: address, communication user and password |
| `RUN_LIVE` | none | `1` switches on `test_live.py`. Do not set `ENTERPRISE_URL` at the same time |
| `TRACE_DIR` | none | Folder for the spans |

The logins of the mock, such as `sap-user` with `lab-only`, stand in a public file and protect nothing.
## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Leave `ENTERPRISE_URL` set. Then:

    unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
    python case_tools.py cust_001 "What is still open for me?"

Step 7 of the lab shows the costs and what to look at. This was run once on 30 December 2026.

Salesforce, ServiceNow, Jira and SAP were always mocks.


## Production-ready extension

For the original lab checkpoint, run python -m pytest -q tests --ignore=tests/test_production_ready.py. The production tests are expected to fail until the two new starter exercises are implemented.

### Tenant-scoped versioned identity mapping

Try overlapping IDs across tenants, duplicate mappings and expiration.



```bash
python starter/identity_mapping_demo.py
python -m pytest -q tests/test_production_ready.py -k identity_mapping
python solution/identity_mapping_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k identity_mapping
```

### Cross-system completeness and partial-result contract

Change ERP timeout to empty, then denied with a synthetic row. Check no denied row is returned.



```bash
python starter/completeness_demo.py
python -m pytest -q tests/test_production_ready.py -k completeness
python solution/completeness_demo.py
python -m pytest -q tests/test_production_ready.py --target solution -k completeness
```


After both new exercises pass, run python -m pytest -q tests --target solution to verify the full reference suite, then python -m pytest -q tests for your completed starter. All production demos are local simulations; no real service or payment is called.
