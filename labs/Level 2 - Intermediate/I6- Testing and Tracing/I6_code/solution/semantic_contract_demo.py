def validate_order(payload, expected_owner, expected_currency="INR"):
    if payload.get("version") != "1":
        raise ValueError("version")
    if payload.get("unit") != "minor" or payload.get("currency") != expected_currency:
        raise ValueError("units")
    if payload.get("owner") != expected_owner:
        raise ValueError("owner")
    amount = payload.get("amount")
    if type(amount) is not int or amount < 0:
        raise ValueError("amount")
    return amount

if __name__ == "__main__":
    p = {"version":"1","unit":"minor","currency":"INR","owner":"c1","amount":12500}
    print(validate_order(p, "c1"))
    try:
        validate_order({**p,"unit":"major"}, "c1")
    except ValueError as e:
        print("rejected:", e)
