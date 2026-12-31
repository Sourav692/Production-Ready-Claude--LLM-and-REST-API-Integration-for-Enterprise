import re
from types import MappingProxyType

ORIGINS = MappingProxyType({"orders": "https://orders.example.invalid"})

def build_order_url(service, order_id):
    # TODO: Use only fixed registered service origins and strict order identifiers.
    raise NotImplementedError("Complete the production lab exercise")

def accept_response(status):
    # TODO: Reject redirects and accept only expected success status.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    print(build_order_url("orders","ord_0001"))
    try:
        build_order_url("unregistered","ord_0001")
    except PermissionError:
        print("destination denied")
