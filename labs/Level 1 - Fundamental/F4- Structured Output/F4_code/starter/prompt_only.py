"""Ask for JSON in words only, three times. This is the version that we do not want."""
import json

from first_call import ask

SYSTEM = """Triage the support ticket. Return only JSON with the keys
category, priority (1 to 4), summary and needs_human."""

for number in range(1, 4):
    raw = ask("Order ord_0001 was charged twice.", system=SYSTEM)
    print(f"--- answer {number}\n{raw}")
    try:
        ticket = json.loads(raw)
        print("urgent:", ticket["priority"] <= 2)
    except (json.JSONDecodeError, TypeError) as e:
        print(f"{type(e).__name__}: {e}")
