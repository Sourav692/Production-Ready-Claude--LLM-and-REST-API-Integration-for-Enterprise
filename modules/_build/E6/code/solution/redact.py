"""Personal data stays here: Claude and the logs get placeholders such as [EMAIL_1].

Try it: python redact.py "I am at asha@example.com, card 4111 1111 1111 1111" """
import logging
import re
import sys
import unicodedata

# [patterns]
PATTERNS = [
    ("KEY", re.compile(r"\b(?:sk-ant-|whsec_)[\w+/=-]{16,}")),  # some customers paste a key into a ticket
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w")),
    ("CARD", re.compile(r"(?<!\w)\d(?:[ -]?\d){12,30}(?!\w)")),  # one or more numbers. card_in() looks for the card
    ("PHONE", re.compile(r"(?<!\w)(?:(?:\+|00)?91[ .-]?|0[ -]?)?\(?[6-9](?:[ .()-]{0,2}\d){9}(?!\w)")),
]
NEVER_BACK = ("[CARD_", "[KEY_")  # nobody needs to read these again
# [/patterns]


# [clean]
INVISIBLE = re.compile("[\u200b\u2060\ufeff\U000e0000-\U000e007f]")  # not U+200C and U+200D: Hindi and Bengali use them


def clean(text: str) -> str:
    """Take out characters that nobody can see, and write all digits as 0 to 9."""
    text = INVISIBLE.sub("", text)
    return "".join(str(unicodedata.decimal(c, c)) for c in text)
# [/clean]


# [card]
def luhn(digits: str) -> bool:
    """The check sum of every payment card."""
    twice = [sum(divmod(int(d) * 2, 10)) for d in digits[-2::-2]]
    return (sum(map(int, digits[-1::-2])) + sum(twice)) % 10 == 0


def card_in(text: str) -> str | None:
    """The longest run of whole groups that is a card number. "4111 1111 1111 1111 12/28" has the date behind it."""
    groups = list(re.finditer(r"\d+", text))
    runs = [text[a.start():b.end()] for i, a in enumerate(groups) for b in groups[i:]]
    return max((run for run in runs if 13 <= len(digits_of(run)) <= 19 and luhn(digits_of(run))), key=len, default=None)


def digits_of(text: str) -> str:
    return re.sub(r"\D", "", text)
# [/card]


# [redactor]
class Redactor:
    """Swaps personal data for placeholders that stay the same. One instance for each conversation."""

    def __init__(self):
        self.tokens: dict[tuple[str, str], str] = {}  # (kind, value in one spelling) -> placeholder
        self.back: dict[str, str] = {}  # placeholder -> what the reader wrote

    def token(self, kind: str, value: str, readers_own: bool) -> str:
        digits = digits_of(value)
        same = {"EMAIL": value.lower(), "PHONE": digits[-10:], "CARD": digits}.get(kind, value)
        number = sum(k == kind for k, _ in self.tokens) + 1
        token = self.tokens.setdefault((kind, same), f"[{kind}_{number}]")
        if readers_own and not token.startswith(NEVER_BACK):
            self.back.setdefault(token, value)
        return token

    def redact(self, text: str, readers_own: bool = False) -> str:
        """readers_own: the reader of the answer wrote this text, so restore() may show its data again."""
        def swap(kind: str, found: str) -> str:
            if kind != "CARD":
                return self.token(kind, found, readers_own)
            card = card_in(found)
            if card is None:
                return found  # a long number, but no card
            before, _, after = found.partition(card)
            return before + self.token(kind, card, readers_own) + after

        text = clean(text)
        for kind, pattern in PATTERNS:
            text = pattern.sub(lambda m, kind=kind: swap(kind, m[0]), text)
        return text

    def data(self, value):
        """The same for the result of a tool: every text in it, however deep."""
        if isinstance(value, str):
            return self.redact(value)
        if isinstance(value, dict):
            return {name: self.data(part) for name, part in value.items()}
        return [self.data(part) for part in value] if isinstance(value, list) else value

    def restore(self, text: str) -> str:
        """Only for the person who wrote the text with readers_own. One pass, so a value cannot bring in another one."""
        return re.sub(r"\[[A-Z]+_\d+\]", lambda m: self.back.get(m[0], m[0]), text)
# [/redactor]


# [links]
OUR_HOSTS = {"shop.example"}
LINK = re.compile(r"""(?:\w+:)?//([^\s/?#"'<>)\]]*)[^\s"'<>)\]]*|\bwww\.[^\s"'<>)\]]+""", re.IGNORECASE)


def without_links(text: str) -> str:
    """A link can carry data out, and an image does it without a click. Only our own addresses may stay."""
    return LINK.sub(lambda m: m[0] if (m[1] or "").lower() in OUR_HOSTS else "[link removed]", text)
# [/links]


# [logs]
class SafeFormatter(logging.Formatter):
    """The last door before a log: covers the message, its arguments and the traceback."""

    def format(self, record: logging.LogRecord) -> str:
        return Redactor().redact(super().format(record))


def safe_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(SafeFormatter("%(message)s"))
    logging.basicConfig(handlers=[handler])
# [/logs]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    mask = Redactor()
    print("to Claude:  ", hidden := mask.redact(sys.argv[1], readers_own=True))
    print("to the user:", mask.restore(hidden))
