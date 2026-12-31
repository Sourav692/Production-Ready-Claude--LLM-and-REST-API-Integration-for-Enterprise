def pack(limit, output, margin, pinned, groups):
    costs = [limit, output, margin] + [n for _, n in pinned + groups]
    if any(type(n) is not int or n < 0 for n in costs):
        raise ValueError("nonnegative integer counts required")
    remaining = limit - output - margin - sum(n for _, n in pinned)
    if remaining < 0:
        raise ValueError("pinned context exceeds budget")
    kept = []
    for item in reversed(groups):
        if item[1] > remaining:
            if not kept:
                raise ValueError("latest group exceeds budget")
            break
        kept.append(item)
        remaining -= item[1]
    return pinned + list(reversed(kept))

if __name__ == "__main__":
    print(pack(100, 20, 10, [("policy", 20)],
               [("older", 25), ("tool_pair", 30), ("latest", 15)]))
