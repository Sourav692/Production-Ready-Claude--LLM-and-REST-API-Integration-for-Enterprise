from defusedxml import ElementTree as ET

SOAP = "{http://schemas.xmlsoap.org/soap/envelope/}"
OP = "{urn:resolvedesk:balance:v1}"
NIL = "{http://www.w3.org/2001/XMLSchema-instance}nil"

def balance(raw, correlation):
    if len(raw) > 65536:
        raise ValueError("size")
    root = ET.fromstring(raw, forbid_dtd=True)
    if root.tag != SOAP + "Envelope":
        raise ValueError("envelope")
    bodies = root.findall(SOAP + "Body")
    if len(bodies) != 1 or len(bodies[0]) != 1:
        raise ValueError("body")
    response = bodies[0][0]
    if response.tag != OP + "BalanceResponse" or response.get("correlation") != correlation:
        raise ValueError("binding")
    amounts = response.findall(OP + "AmountMinor")
    if len(amounts) != 1:
        raise ValueError("amount")
    amount = amounts[0]
    if len(amount):
        raise ValueError("amount")
    if amount.get(NIL) in ("true","1"):
        if (amount.text or "").strip():
            raise ValueError("nil content")
        return None
    text = (amount.text or "").strip()
    if not text.isascii() or not text.isdecimal():
        raise ValueError("amount")
    return int(text)

def example(value="0"):
    return (f'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            f'xmlns:b="urn:resolvedesk:balance:v1" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<s:Body><b:BalanceResponse correlation="r1">{value}</b:BalanceResponse></s:Body></s:Envelope>').encode()

if __name__ == "__main__":
    print(balance(example("<b:AmountMinor>0</b:AmountMinor>"), "r1"))
    print(balance(example('<b:AmountMinor xsi:nil="true"/>'), "r1"))
