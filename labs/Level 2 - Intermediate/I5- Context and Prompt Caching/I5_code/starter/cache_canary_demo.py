def gate(baseline, candidate, minimum=3, tolerance=0.0):
    # TODO: Match unique cohorts; apply minimum sample, quality and cost-per-success gates.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    a = [(str(i), True, 10) for i in range(3)]
    print(gate(a, [(str(i), True, 6) for i in range(3)]))
    print(gate(a, [("0", True, 1), ("1", False, 1), ("2", True, 1)]))
