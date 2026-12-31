def combine(required, results):
    facts, statuses = {}, {}
    allowed = {"ok", "empty", "timeout", "denied", "not_queried"}
    for source in required:
        status, rows = results.get(source, ("not_queried", []))
        if status not in allowed or (status == "empty" and rows):
            raise ValueError("invalid source outcome")
        statuses[source] = status
        if status == "ok":
            facts[source] = rows
        elif status == "empty":
            facts[source] = []
    complete = all(s in {"ok","empty"} for s in statuses.values())
    return {"complete": complete, "facts": facts, "status": statuses}

if __name__ == "__main__":
    print(combine(["CRM","ERP"], {"CRM":("ok",["ticket-1"]),
                                "ERP":("timeout",[])}))
