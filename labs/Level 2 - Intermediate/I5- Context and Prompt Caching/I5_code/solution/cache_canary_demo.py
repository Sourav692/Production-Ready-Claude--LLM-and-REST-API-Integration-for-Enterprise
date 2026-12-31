def gate(baseline, candidate, minimum=3, tolerance=0.0):
    def index(rows):
        result = {}
        for task, ok, cost in rows:
            if task in result or type(ok) is not bool or cost < 0:
                raise ValueError("invalid task outcome")
            result[task] = (ok, cost)
        return result
    a, b = index(baseline), index(candidate)
    if a.keys() != b.keys() or len(a) < minimum:
        return "hold: cohort"
    sa, sb = sum(x[0] for x in a.values()), sum(x[0] for x in b.values())
    if not sa or not sb or sb / len(b) < sa / len(a) - tolerance:
        return "hold: quality"
    ca, cb = sum(x[1] for x in a.values()), sum(x[1] for x in b.values())
    return "promote" if cb * sa < ca * sb else "hold: cost"

if __name__ == "__main__":
    a = [(str(i), True, 10) for i in range(3)]
    print(gate(a, [(str(i), True, 6) for i in range(3)]))
    print(gate(a, [("0", True, 1), ("1", False, 1), ("2", True, 1)]))
