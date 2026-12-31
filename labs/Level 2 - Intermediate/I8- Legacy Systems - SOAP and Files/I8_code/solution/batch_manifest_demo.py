import csv
import hashlib
from io import StringIO
from threading import Lock

class Snapshot:
    def __init__(self):
        self.sequence, self.rows = 0, []
        self.lock = Lock()

    def publish(self, raw, manifest):
        if manifest["schema"] != 1 or hashlib.sha256(raw).hexdigest() != manifest["sha256"]:
            raise ValueError("manifest")
        reader = csv.DictReader(StringIO(raw.decode("utf-8")))
        if reader.fieldnames != ["id","amount_minor"]:
            raise ValueError("columns")
        rows = [(r["id"],int(r["amount_minor"])) for r in reader]
        if len({i for i,_ in rows}) != len(rows) or any(not i or n < 0 for i,n in rows):
            raise ValueError("rows")
        if len(rows) != manifest["count"] or sum(n for _,n in rows) != manifest["total_minor"]:
            raise ValueError("control totals")
        with self.lock:
            if manifest["sequence"] <= self.sequence:
                raise ValueError("stale")
            self.sequence, self.rows = manifest["sequence"], rows

if __name__ == "__main__":
    raw = b"id,amount_minor\nA,100\nB,200\n"
    m = {"schema":1,"sha256":hashlib.sha256(raw).hexdigest(),
         "sequence":1,"count":2,"total_minor":300}
    s = Snapshot()
    s.publish(raw,m)
    print(s.sequence, s.rows)
