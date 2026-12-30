"""What we expect from the systems that we call. Only the fields that our code reads."""
from jsonschema import Draft202012Validator


# [problems]
def problems(contract: dict, answer) -> list[str]:
    """Where the answer breaks the contract. Empty: it does not. Never a value: a sandbox holds copies of real people."""
    # TODO step 3: one line for each error of the validator: where it is (e.json_path), and what is wrong.
    # e.message quotes the value, except when a required field is missing. For the rest, use e.validator.
    return []
# [/problems]


# [orders]
TEXT, WHOLE = {"type": "string"}, {"type": "integer"}

# TODO step 3: our code reads id, customer_id, status, amount, refunded and created_at.
# The two amounts are whole rupees, and created_at starts like 2026-11-20T.
ORDER = {
    "type": "object",
}
ORDERS_PAGE = {
    "type": "object",
    "required": ["data", "next_cursor"],
    "properties": {"data": {"type": "array", "minItems": 1, "items": ORDER},  # an empty page would prove nothing
                   "next_cursor": {"type": ["string", "null"]}},
}
# [/orders]

# [salesforce]
# TODO step 3: done and records are required. There is at least one record, with Id, Subject and Status.
# Subject may be null. If done is false, nextRecordsUrl must be there too.
SALESFORCE_PAGE = {
    "type": "object",
}
# [/salesforce]
