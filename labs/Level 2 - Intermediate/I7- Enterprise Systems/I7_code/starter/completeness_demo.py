def combine(required, results):
    # TODO: Validate source status, include only authorized success facts, compute completeness.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    print(combine(["CRM","ERP"], {"CRM":("ok",["ticket-1"]),
                                "ERP":("timeout",[])}))
