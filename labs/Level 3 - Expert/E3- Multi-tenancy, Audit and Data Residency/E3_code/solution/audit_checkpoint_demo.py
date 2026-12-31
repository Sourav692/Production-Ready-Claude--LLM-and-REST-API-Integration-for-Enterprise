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
    a_tenant, sequence, head = anchor
    if a_tenant != tenant or sequence < 1 or len(rows) < sequence:
        return False
    prev = GENESIS
    for i,(n,event,h) in enumerate(rows,1):
        if n != i or h != digest(tenant,n,event,prev):
            return False
        if i == sequence and h != head:
            return False
        prev = h
    return True

if __name__ == "__main__":
    rows = chain("A",["proposed","approved","paid"])
    anchor = ("A",3,rows[-1][2])
    print(verify("A",rows,anchor))
    print(verify("A",rows[:-1],anchor))
    print(verify("B",rows,anchor))
