def validate_order(payload, expected_owner, expected_currency="INR"):
    # TODO: Validate supported version, units, currency, owner and integer amount.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    p = {"version":"1","unit":"minor","currency":"INR","owner":"c1","amount":12500}
    print(validate_order(p, "c1"))
    try:
        validate_order({**p,"unit":"major"}, "c1")
    except ValueError as e:
        print("rejected:", e)
