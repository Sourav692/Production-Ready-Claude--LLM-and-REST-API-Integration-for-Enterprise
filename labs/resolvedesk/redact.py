import re

PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w")),
    ("CARD", re.compile(r"\b\d(?:[ -]?\d){12,18}\b")),
    ("PHONE", re.compile(r"(?<!\w)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\w)")),
]


def _luhn(value: str) -> bool:
    digits = [int(c) for c in value if c.isdigit()][::-1]
    total = sum(digits[0::2]) + sum(sum(divmod(d * 2, 10)) for d in digits[1::2])
    return total % 10 == 0


class Redactor:
    """Swaps PII for stable placeholders. Keep one instance per ticket."""

    def __init__(self):
        self._by_value: dict[str, str] = {}

    def redact(self, text: str) -> str:
        for label, pattern in PATTERNS:
            def swap(m, label=label):
                value = m.group()
                if label == "CARD" and not _luhn(value):
                    return value  # a long order number, not a card
                if value not in self._by_value:
                    n = sum(v.startswith(f"[{label}_") for v in self._by_value.values())
                    self._by_value[value] = f"[{label}_{n + 1}]"
                return self._by_value[value]
            text = pattern.sub(swap, text)
        return text

    def restore(self, text: str) -> str:
        for value, token in self._by_value.items():
            if not token.startswith("[CARD_"):  # never put a card number back
                text = text.replace(token, value)
        return text
