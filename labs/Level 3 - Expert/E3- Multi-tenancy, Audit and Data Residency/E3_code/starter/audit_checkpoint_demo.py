import hashlib
import json

GENESIS = "0" * 64

def digest(tenant, n, event, prev):
    data = json.dumps([tenant,n,event,prev],separators=(",",":"),sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()

def chain(tenant, events):
    rows, prev = [], GENESIS
    for n,event in enumerate(events,1):
        head = digest(tenant,n,event,prev)
        rows.append((n,event,head))
        prev = head
    return rows

def verify(tenant, rows, anchor):
    # TODO: Validate tenant and checkpoint length, recompute entire chain, compare anchor at its exact sequence.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    rows = chain("A",["proposed","approved","paid"])
    anchor = ("A",3,rows[-1][2])
    print(verify("A",rows,anchor))
    print(verify("A",rows[:-1],anchor))
    print(verify("B",rows,anchor))
