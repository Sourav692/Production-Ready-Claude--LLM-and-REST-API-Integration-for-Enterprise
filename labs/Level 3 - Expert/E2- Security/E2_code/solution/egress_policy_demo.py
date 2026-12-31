import re
from types import MappingProxyType

ORIGINS = MappingProxyType({"orders": "https://orders.example.invalid"})

def build_order_url(service, order_id):
    if service not in ORIGINS:
        raise PermissionError("destination denied")
    if not isinstance(order_id, str) or re.fullmatch(r"ord_[0-9]{4}", order_id) is None:
        raise ValueError("invalid order id")
    return f"{ORIGINS[service]}/v1/orders/{order_id}"

def accept_response(status):
    if 300 <= status < 400:
        raise PermissionError("redirect denied")
    return status == 200

if __name__ == "__main__":
    print(build_order_url("orders","ord_0001"))
    try:
        build_order_url("unregistered","ord_0001")
    except PermissionError:
        print("destination denied")
