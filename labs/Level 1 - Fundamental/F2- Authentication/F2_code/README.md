# F2 code: a login for the mock Orders API

Needs Python 3.11 or newer. It makes no Claude calls and costs nothing.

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
- `solution/`: the finished lab and the challenge
- `tests/`: the same tests check either folder

`crm_client.py` is the unchanged file from the course archive. The login works
without touching it.

## Test

    python -m pytest -q tests                      # your code. At the start: 33 failed, 35 passed, 8 skipped
    python -m pytest -q tests --target solution    # the solution: 76 passed

## Run

    cd starter        # or: cd solution
    python orders_auth.py add resolvedesk orders:read refunds:write

Put the printed `ORDERS_CLIENT_ID` and `ORDERS_CLIENT_SECRET` into the environment,
then start the server in one terminal and a client in another:

    python -m uvicorn orders_api:app --port 9001
    python load_test.py burst

| Setting | Default | Meaning |
|---|---|---|
| `ORDERS_CLIENT_ID`, `ORDERS_CLIENT_SECRET` | none | The client's login |
| `ORDERS_SIGNING_KEY` | random at each start | Signs the tokens. Use at least 32 random bytes |
| `ORDERS_TOKEN_SECONDS` | 60 | Life of a token |
| `ORDERS_TOKEN_LIMIT` | 10 | Token requests per client in 10 seconds |
| `ORDERS_FAIL_RATE` | 0.20 | Share of requests that get 503 before any work |
| `ORDERS_SLOW_RATE` | 0.05 | Share of requests delayed after the work |
| `ORDERS_SLOW_SECONDS` | 10 | Length of that delay |
| `ORDERS_DB` | orders.db | SQLite file with the orders and the clients |

Traffic is plain HTTP. Keep the server on 127.0.0.1, which is uvicorn's default.
`user_login.py` accepts any customer without a password and is for this lab only.
