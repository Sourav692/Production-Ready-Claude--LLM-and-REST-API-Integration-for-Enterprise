"""What we expect from the systems that we call. Only the fields that our code reads."""
from jsonschema import Draft202012Validator


def problems(contract: dict, answer) -> list[str]:
    """Where the answer breaks the contract. Empty: it does not. Never a value: a sandbox holds copies of real people."""
    found = sorted(Draft202012Validator(contract).iter_errors(answer), key=lambda e: e.json_path)
    return [f"{e.json_path}: " + (e.message if e.validator == "required" else f"{e.validator} must be {e.validator_value!r}")
            for e in found]


TEXT, WHOLE = {"type": "string"}, {"type": "integer"}

ORDER = {
    "type": "object",
    "required": ["id", "customer_id", "status", "amount", "refunded", "created_at"],
    "properties": {"id": TEXT, "customer_id": TEXT, "status": TEXT, "amount": WHOLE, "refunded": WHOLE,
                   "created_at": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}T"}},
}
ORDERS_PAGE = {
    "type": "object",
    "required": ["data", "next_cursor"],
    "properties": {"data": {"type": "array", "minItems": 1, "items": ORDER},  # an empty page would prove nothing
                   "next_cursor": {"type": ["string", "null"]}},
}

SALESFORCE_PAGE = {
    "type": "object",
    "required": ["done", "records"],
    "properties": {
        "done": {"type": "boolean"},
        "nextRecordsUrl": TEXT,
        "records": {"type": "array", "minItems": 1, "items": {
            "type": "object",
            "required": ["Id", "Subject", "Status", "IsClosed", "ContactEmail"],
            "properties": {"Id": TEXT, "Subject": {"type": ["string", "null"]}, "Status": TEXT,
                           "IsClosed": {"type": "boolean"}, "ContactEmail": {"type": ["string", "null"]}}}},
    },
    # not the last page: then there must be a link to the next one
    "if": {"properties": {"done": {"const": False}}},
    "then": {"required": ["nextRecordsUrl"]},
}


def rows(required: dict) -> dict:
    """A list with at least one row that has these fields."""
    return {"type": "array", "minItems": 1,
            "items": {"type": "object", "required": list(required), "properties": required}}


SERVICENOW_PAGE = {"type": "object", "required": ["result"], "properties": {"result": rows({
    "number": TEXT, "short_description": TEXT, "state": TEXT, "active": {"enum": ["true", "false"]}, "caller_id": TEXT})}}

JIRA_PAGE = {"type": "object", "required": ["issues"], "properties": {"nextPageToken": TEXT, "issues": rows({
    "key": TEXT, "fields": {
        "type": "object", "required": ["summary", "status", "reporter"], "properties": {
            "summary": TEXT,
            "status": {"type": "object", "required": ["name", "statusCategory"], "properties": {
                "statusCategory": {"type": "object", "required": ["key"]}}},
            "reporter": {"type": "object", "required": ["accountId"]}}}})}}

SAP_PAGE = {"type": "object", "required": ["d"], "properties": {"d": {
    "type": "object", "required": ["results"], "properties": {"__next": TEXT, "results": rows({
        "SalesOrder": TEXT, "PurchaseOrderByCustomer": TEXT, "SoldToParty": TEXT, "OverallSDProcessStatus": TEXT})}}}}
