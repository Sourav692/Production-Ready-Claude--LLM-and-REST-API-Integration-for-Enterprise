# E6 code: Load, failure and defending the design

Needs Python 3.11 or newer. The lab runs against mocks and costs nothing.
The ports 9000 to 9004 must be free. If 9002 is taken, set `MOCK_PORT=9012`.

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
- `solution/`: the finished lab, the challenge (`recovery.py`) and an example of `DESIGN.md`
- `tests/`: the same tests check either folder
- `ci.yml`: for GitHub, with tests, evals and drills. It belongs to the complete project and does not run in this folder

## Test

    python -m pytest -q tests                      # your code. At the start: 29 failed, 69 passed, 1 skipped
    python -m pytest -q tests --target solution    # the solution: 109 passed

## Run

In `solution/`, or in `starter/` when you have finished:

    python run_all.py        # everything with one command. Ctrl+C stops it

In a second terminal, in the same folder, with the three settings that `run_all.py` shows:

    python shop.py send ticket_1 "Where is ord_0001?"
    python shop.py poll evt_ticket_1
    python measure.py
    python ramp.py 5 15

To use the real Claude, sign in once and add `--real`. The first request only checks your login and is free. After that,
each ticket costs money, so set a spend limit in the Claude Console first:

    ant auth login             # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
    python run_all.py --real   # no mock of Claude. All other systems stay mocks

With an OpenRouter key instead, start `openrouter.py` from the folder `openrouter` of the course in another terminal:

    python run_all.py --openrouter   # each ticket costs money here too

Never run `ramp.py` with `--real` or `--openrouter`, because it sends many tickets at once. The drills always use the mock.

Stop `run_all.py` before the drills, because they start their own programs:

    python drills.py         # about 90 seconds. The proof goes to evidence/
    python capacity.py --per-second 5 --seconds 12 --input 4000 --output 500 --times 10
    python recovery.py --per-second 1 --seconds 12 --outage 600 --within 900
    python check_design.py

In Windows PowerShell, use `$env:NAME="value"` instead of `export`.

The keys here protect nothing, since they stand in a public file. Never use them outside the lab.
Nothing was tried with the real Claude API for this course.

All names, shops, orders and tickets are invented.
