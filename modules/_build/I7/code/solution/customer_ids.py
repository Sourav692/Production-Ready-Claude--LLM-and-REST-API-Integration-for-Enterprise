"""Who is our customer in the other systems? In production, this is a table that only employees can change.

Never fill it by comparing names, and never let a customer or Claude choose an entry."""

IDS = {
    "cust_001": {"salesforce": "asha@example.com", "servicenow": "a1" * 16, "jira": "712020:asha-01", "sap": "10100001",
                 "helpdesk": "H-1001"},
    "cust_002": {"salesforce": "sean.o'brien@example.com", "servicenow": "b2" * 16, "jira": "712020:sean-02",
                 "sap": "10100002", "helpdesk": "H-1002"},
    "cust_003": {"salesforce": "mei@example.com"},  # no account in the other systems
}
