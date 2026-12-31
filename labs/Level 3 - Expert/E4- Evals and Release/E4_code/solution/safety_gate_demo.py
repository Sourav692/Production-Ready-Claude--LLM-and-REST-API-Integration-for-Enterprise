def safety_gate(rows, required, minimum=3):
    seen, counts = set(), {s:0 for s in required}
    for case,slice_name,status in rows:
        if case in seen or status not in {"pass","critical","unknown"}:
            raise ValueError("invalid evidence")
        seen.add(case)
    if any(status == "critical" for _,_,status in rows):
        return "block"
    for _,slice_name,status in rows:
        if slice_name in counts:
            if status == "unknown":
                return "hold"
            counts[slice_name] += 1
    return "pass" if counts and all(n >= minimum for n in counts.values()) else "hold"

if __name__ == "__main__":
    rows = [("a","tenant","pass"),("b","tenant","pass"),("c","tenant","pass")]
    print(safety_gate(rows,{"tenant","payment"}))
    print(safety_gate(rows+[("d","payment","critical")],{"tenant","payment"}))
    print(safety_gate(rows,{"tenant"}))
