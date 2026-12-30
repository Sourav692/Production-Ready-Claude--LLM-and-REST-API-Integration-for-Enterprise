# E4 code: Evals and release

Needs Python 3.11 or newer. The lab runs against a mock and costs nothing.
**All scores are invented.** `mock_quality.py` plans the mistakes. They say nothing about the real Claude.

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
- `solution/`: the finished lab and the challenge (`guard.py`)
- `tests/`: the same tests check either folder. `update_tests_e4.py` is for the project step
- `evals.yml`: a workflow for GitHub Actions. Copy it to `.github/workflows/` in the project

## Test

    python -m pytest -q tests                      # your code. At the start: 52 failed, 39 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 102 passed

## Run

No other terminal is needed. The programs start the mock themselves. In `solution/`, or in `starter/` when you have finished:

    python prompts.py
    python evals.py golden.jsonl --version v1
    python evals.py golden.jsonl --version v2 --against v1 --runs 5
    python judge.py judged.jsonl
    python release.py shadow v2
    JOBS_DB=shadow.db python rehearse.py
    python release.py candidate v2 --shops second_shop
    python release.py rollback

In Windows PowerShell, use `$env:JOBS_DB="shadow.db"` first, and then `python rehearse.py`.

## Run against the real API (optional, billed)

Put `ANTHROPIC_API_KEY=<your key>` into a file `.env`, in this folder or in one above it. Then:

    unset ANTHROPIC_BASE_URL ANTHROPIC_API_KEY
    RUN_LIVE=1 python evals.py golden.jsonl --version v2

Step 7 of the lab shows the costs and what to look at. This was not run for this course.

`RUN_LIVE=1` makes `evals.py` and `judge.py` ask the real Claude, which costs money.

All names, shops, orders and tickets are invented.
