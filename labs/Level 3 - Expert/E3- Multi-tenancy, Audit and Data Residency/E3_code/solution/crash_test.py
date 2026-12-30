"""Stops an import in the middle, as a power cut would, and looks at what is left.

python crash_test.py"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import payments
from make_payments import deliver

ROWS = 5000


def big_file(inbox: Path) -> Path:
    lines = [f"ord_{n:04},cust_001,Asha Rao,{n},received\n" for n in range(ROWS)]
    return deliver(inbox, 1, ("order_id,customer_id,payer,amount_inr,status\n" + "".join(lines)).encode(), ROWS)


def die_in_the_middle(folder: Path) -> None:
    with payments.connect(str(folder / "payments.db")) as db:
        db.set_progress_handler(lambda: os._exit(9) if db.total_changes > ROWS / 2 else 0, 100)  # no cleanup, no goodbye
        payments.import_file(db, next((folder / "inbox").glob("*.csv")))


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        path = big_file(Path(name) / "inbox")
        code = subprocess.run([sys.executable, __file__, "die", name]).returncode
        with payments.connect(str(Path(name) / "payments.db")) as db:
            def count() -> str:
                return " and ".join(f"{db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]} {table}" for table in ("payments", "files"))
            print(f"the import died with code {code}. In the database: {count()}")
            print(f"second try: {payments.import_file(db, path)}. In the database: {count()}")


if __name__ == "__main__":
    die_in_the_middle(Path(sys.argv[2])) if sys.argv[1:2] == ["die"] else main()
