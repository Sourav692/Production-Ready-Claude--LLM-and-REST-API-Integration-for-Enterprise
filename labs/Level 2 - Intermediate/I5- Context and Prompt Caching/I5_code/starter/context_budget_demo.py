def pack(limit, output, margin, pinned, groups):
    # TODO: Reserve required capacity, preserve pinned entries, take only a contiguous recent suffix.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    print(pack(100, 20, 10, [("policy", 20)],
               [("older", 25), ("tool_pair", 30), ("latest", 15)]))
