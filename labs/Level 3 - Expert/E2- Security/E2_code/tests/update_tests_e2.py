"""The refund tests from I2 describe the time before the approvals. This changes them.

python update_tests_e2.py path/to/tests_f3

resolve() and refund_tool() now need the database with the refunds, and INR 1,001 waits for a person instead of being
refused. Running it twice is harmless."""
import sys
from pathlib import Path

CHANGES = [
    ("def ticket(shop, mock, monkeypatch):", "def ticket(shop, mock, monkeypatch, tmp_path):"),
    ("        from refund_tools import resolve\n", "        import jobs\n        from refund_tools import resolve\n"),
    ("async with AsyncAnthropic(max_retries=0) as client, orders_http(shop[1]) as http:\n                http.timeout = patience\n"
     "                return await resolve(client, CRMClient(http, attempts), customer, ticket, text, **options)",
     "async with AsyncAnthropic(max_retries=0) as client, orders_http(shop[1]) as http:\n                http.timeout = patience\n"
     "                with jobs.connect(str(tmp_path / \"jobs.db\")) as db:\n"
     "                    return await resolve(client, CRMClient(http, attempts), customer, ticket, text, db, **options)"),
    ('    ("Please refund INR 1,001 for ord_0161.", "ord_0161", "needs a colleague"),\n', ""),
    ("def test_refund_checks_the_owner_itself(shop):", "def test_refund_checks_the_owner_itself(shop, jobs_db):"),
    ('refund_tool(CRMClient(http), "cust_001", "ticket_1")', 'refund_tool(CRMClient(http), "cust_001", "ticket_1", jobs_db)'),
]


def main(folder: Path) -> None:
    path = folder / "test_refunds.py"
    if not path.exists():
        sys.exit(f"{path}: not here, so there is nothing to change")
    text = path.read_text(encoding="utf-8")
    if CHANGES[0][1] in text:
        sys.exit(print("test_refunds.py: 0 changes"))
    for old, new in CHANGES:
        if text.count(old) != 1:
            sys.exit(f"test_refunds.py: this line is not there once, so nothing was changed:\n{old}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print(f"test_refunds.py: {len(CHANGES)} changes")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
