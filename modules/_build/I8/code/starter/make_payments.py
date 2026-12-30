"""Plays the bank and puts a payment file into the folder inbox. Every name and number is invented.

python make_payments.py             the file of yesterday, with one bad row
python make_payments.py uploading   the file of today, cut off in the middle, without .done
python make_payments.py cut         the file of today, cut off in the middle, and .done is there anyway
python make_payments.py latin1      the file of today in an old encoding
python make_payments.py fixed       the file of yesterday again, with the bad row repaired
python make_payments.py old         a file from three days ago that arrives late

A second word names another folder: python make_payments.py old late"""
import sys
from datetime import timedelta
from pathlib import Path

from payments import today

ROWS = """order_id,customer_id,payer,amount_inr,status
ord_0001,cust_001,Asha Rao,510,received
ord_0001,cust_001,Asha Rao,510,received
ord_0002,cust_002,"O'Brien, Sean",520,received
ord_0003,cust_003,অনন্যা সেন,530,pending
ord_0004,cust_004,José Díaz,,received
ord_0021,cust_001,Asha Rao,710,returned
"""


def deliver(inbox: Path, days_ago: int, data: bytes, rows: int | None = 6) -> Path:
    inbox.mkdir(exist_ok=True)
    path = inbox / f"payments_{today() - timedelta(days=days_ago)}.csv"
    path.write_bytes(data)
    if rows is not None:
        Path(f"{path}.done").write_text(str(rows))  # last of all
    return path


def main(kind: str = "", folder: str = "inbox") -> None:
    inbox, whole = Path(folder), ROWS.encode()
    half = whole[:whole.index(b"ord_0003")]
    match kind:
        case "":
            path = deliver(inbox, 1, whole)
        case "uploading":
            path = deliver(inbox, 0, half, rows=None)
        case "cut":
            path = deliver(inbox, 0, half)
        case "latin1":
            path = deliver(inbox, 0, ROWS.replace("অনন্যা সেন", "Ananya Sen").encode("latin-1"))
        case "fixed":
            path = deliver(inbox, 1, whole.replace(b",,", b",540,"))
        case "old":
            path = deliver(inbox, 3, whole.replace(b"received", b"pending"))
        case _:
            sys.exit(__doc__)
    print(f"{path}, {path.stat().st_size} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:3])
