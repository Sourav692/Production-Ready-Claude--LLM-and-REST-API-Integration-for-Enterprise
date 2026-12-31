def deletion_status(required, receipts):
    states = {"removed","retained","pending","failed"}
    if any(value not in states for value in receipts.values()):
        raise ValueError("unknown status")
    status = {sink:receipts.get(sink,"pending") for sink in required}
    if any(v in {"pending","failed"} for v in status.values()):
        overall = "open"
    elif any(v == "retained" for v in status.values()):
        overall = "retained"
    else:
        overall = "verified"
    return overall,status

def restore(rows, deleted_tenants):
    return [row for row in rows if row["tenant"] not in deleted_tenants]

if __name__ == "__main__":
    sinks = ["rows","cache","backup"]
    print(deletion_status(sinks,{"rows":"removed","cache":"removed","backup":"retained"})[0])
    print(restore([{"tenant":"A","id":1},{"tenant":"B","id":2}],{"A"}))
