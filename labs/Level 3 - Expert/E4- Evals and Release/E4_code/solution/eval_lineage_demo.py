from collections import defaultdict

def split(rows, cutoff):
    groups, seen = defaultdict(list), set()
    for row in rows:
        if row["id"] in seen:
            raise ValueError("duplicate row")
        seen.add(row["id"])
        groups[row["group"]].append(row)
    parts = {"dev":[],"eval":[],"quarantine":[]}
    for group, items in sorted(groups.items()):
        days = [row["day"] for row in items]
        name = "dev" if max(days) < cutoff else "eval" if min(days) >= cutoff else "quarantine"
        parts[name].extend(row["id"] for row in items)
    return parts

if __name__ == "__main__":
    rows = [{"id":"a","group":"g1","day":1},
            {"id":"b","group":"g2","day":5},
            {"id":"c","group":"g3","day":2},
            {"id":"d","group":"g3","day":6}]
    print(split(rows,5))
