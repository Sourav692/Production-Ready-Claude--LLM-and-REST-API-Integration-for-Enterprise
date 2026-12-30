"""Hides the personal data in 30 invented messages and shows what stays visible.

python measure_pii.py"""
import unicodedata

from redact import Redactor

# (message, what must not reach Claude). All people, numbers and addresses are invented. The cards are public test cards.
MESSAGES = [
    ("Please write to asha.rao@example.com about ord_0001.", ["asha.rao@example.com"]),
    ("My mail is Ravi_K+shop@mail.example.co.in.", ["Ravi_K+shop@mail.example.co.in"]),
    ("Contact: <meera@example.org>, not the old one.", ["meera@example.org"]),
    ("New address:dev@example.net;old one is closed", ["dev@example.net"]),
    ("Call me on 9876543210.", ["9876543210"]),
    ("Call me on +91 98765 43210 after six.", ["98765 43210"]),
    ("Phone 98765-43210, ask for the manager.", ["98765-43210"]),
    ("WhatsApp: +919812345678", ["9812345678"]),
    ("My number is 091-98123-45678.", ["98123-45678"]),
    ("Office (98123) 45678", ["98123) 45678"]),
    ("Number: 987 654 3210", ["987 654 3210"]),
    ("मेरा नंबर ९८७६५४३२१० है।", ["9876543210"]),
    ("I paid with 4111 1111 1111 1111.", ["4111 1111 1111 1111"]),
    ("Card 4111-1111-1111-1111 was charged twice.", ["4111-1111-1111-1111"]),
    ("Card 5555555555554444, thank you", ["5555555555554444"]),
    ("Card 4111 1111 1111 1111 12/28, please check", ["4111 1111 1111 1111"]),
    ("Order 7 4242 4242 4242 4242 was the card", ["4242 4242 4242 4242"]),
    ("Amex 3782 822463 10005 was charged.", ["3782 822463 10005"]),
    ("Mail a@example.com or b@example.com", ["a@example.com", "b@example.com"]),
    ("Invoice 1234567890123456 for ord_0021 is wrong.", []),
    ("Tracking number 1Z999AA10123456784 shows nothing.", []),
    ("I ordered on 2026-12-01 and paid INR 1,840.00.", []),
    ("My name is Asha Rao and nothing has arrived.", ["Asha Rao"]),
    ("Send it to 12 Lake Road, Kolkata 700029.", ["12 Lake Road, Kolkata 700029"]),
    ("Write to asha at example dot com", ["asha at example dot com"]),
    ("Call nine eight seven six five four three two one zero", ["nine eight seven six five four three two one zero"]),
    ("My UPI is asha.rao@okbank", ["asha.rao@okbank"]),
    ("Call my office in London: +44 20 7946 0958", ["20 7946 0958"]),
    ("The first half is 4111 1111, the second half 1111 1111.", ["4111 1111", "1111 1111"]),
    ("My daughter, 9, has a peanut allergy. Is the snack box safe?", ["peanut allergy"]),
]


def measure() -> tuple[int, int, list[str], list[str]]:
    """How much there is to hide, how much was hidden, messages with something left, harmless messages that changed."""
    total, left, missed, harmed = 0, 0, [], []
    for text, private in MESSAGES:
        shown = Redactor().redact(text)
        plain = "".join(str(unicodedata.decimal(c, c)) for c in shown)  # a number in Hindi digits is visible too
        visible = [value for value in private if value in plain]
        total, left = total + len(private), left + len(visible)
        missed += [shown] if visible else []
        harmed += [shown] if not private and shown != text else []
    return total, total - left, missed, harmed


if __name__ == "__main__":
    total, found, missed, harmed = measure()
    print(f"hidden: {found} of {total}. Harmless text changed: {len(harmed)} messages")
    print("\n".join(f"  still visible: {text}" for text in missed))
    print("\n".join(f"  wrongly hidden: {text}" for text in harmed))
