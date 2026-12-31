from defusedxml import ElementTree as ET

SOAP = "{http://schemas.xmlsoap.org/soap/envelope/}"
OP = "{urn:resolvedesk:balance:v1}"
NIL = "{http://www.w3.org/2001/XMLSchema-instance}nil"

def balance(raw, correlation):
    # TODO: Bound and safely parse XML; enforce exact SOAP contract, correlation and typed zero versus nil.
    raise NotImplementedError("Complete the production lab exercise")

def example(value="0"):
    return (f'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            f'xmlns:b="urn:resolvedesk:balance:v1" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<s:Body><b:BalanceResponse correlation="r1">{value}</b:BalanceResponse></s:Body></s:Envelope>').encode()

if __name__ == "__main__":
    print(balance(example("<b:AmountMinor>0</b:AmountMinor>"), "r1"))
    print(balance(example('<b:AmountMinor xsi:nil="true"/>'), "r1"))
