def safety_gate(rows, required, minimum=3):
    # TODO: Validate evidence, block critical events, hold missing/unknown slices, enforce minimum.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    rows = [("a","tenant","pass"),("b","tenant","pass"),("c","tenant","pass")]
    print(safety_gate(rows,{"tenant","payment"}))
    print(safety_gate(rows+[("d","payment","critical")],{"tenant","payment"}))
    print(safety_gate(rows,{"tenant"}))
