import csv
import hashlib
from io import StringIO
from threading import Lock

class Snapshot:
    def __init__(self):
        self.sequence, self.rows = 0, []
        self.lock = Lock()

    def publish(self, raw, manifest):
        # TODO: Validate bytes, schema, rows and controls; atomically reject stale sequence and publish.
        raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    raw = b"id,amount_minor\nA,100\nB,200\n"
    m = {"schema":1,"sha256":hashlib.sha256(raw).hexdigest(),
         "sequence":1,"count":2,"total_minor":300}
    s = Snapshot()
    s.publish(raw,m)
    print(s.sequence, s.rows)
