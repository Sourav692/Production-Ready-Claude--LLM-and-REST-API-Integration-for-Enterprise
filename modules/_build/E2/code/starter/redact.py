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
    ("CARD", re.compile(r"\b\d(?:[ -]?\d){12,18}\b")),
    # TODO step 4: numbers beside a card make a longer run of digits. Allow up to 31 digits, and no letter beside them.
    ("PHONE", re.compile(r"(?<!\w)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\w)")),
    # TODO step 4: 10 digits, the first one 6 to 9, with up to two of space . ( ) - before each other digit. In front:
    # perhaps +91, 0091, 91 or 0 with one separator, and perhaps a bracket.
]
NEVER_BACK = ("[CARD_", "[KEY_")  # nobody needs to read these again
# [/patterns]


# [clean]
INVISIBLE = re.compile("[\u200b\u2060\ufeff\U000e0000-\U000e007f]")  # not U+200C and U+200D: Hindi and Bengali use them


def clean(text: str) -> str:
    """Take out characters that nobody can see, and write all digits as 0 to 9."""
    # TODO step 4: remove INVISIBLE. Then write every decimal digit as 0 to 9: unicodedata.decimal(c, c) gives its value.
    return text
# [/clean]


# [card]
def luhn(digits: str) -> bool:
    """The check sum of every payment card."""
    twice = [sum(divmod(int(d) * 2, 10)) for d in digits[-2::-2]]
    return (sum(map(int, digits[-1::-2])) + sum(twice)) % 10 == 0


def card_in(text: str) -> str | None:
    """The longest run of whole groups that is a card number. "4111 1111 1111 1111 12/28" has the date behind it."""
    # TODO step 4: the card can have other numbers beside it. Try every run of whole groups of digits. Keep the runs with
    # 13 to 19 digits that pass luhn(), and return the longest one.
    return text if 13 <= len(digits_of(text)) <= 19 and luhn(digits_of(text)) else None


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
        same = value  # TODO step 4: one spelling for each kind. EMAIL: lower case. PHONE: the last 10 digits. CARD: digits
        number = sum(k == kind for k, _ in self.tokens) + 1
        token = self.tokens.setdefault((kind, same), f"[{kind}_{number}]")
        self.back.setdefault(token, value)  # TODO step 4: only if readers_own, and never for NEVER_BACK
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
        # TODO step 4: redact a str. Go into every dict and list. Return everything else as it is.
        return value

    def restore(self, text: str) -> str:
        """Only for the person who wrote the text with readers_own. One pass, so a value cannot bring in another one."""
        return re.sub(r"\[[A-Z]+_\d+\]", lambda m: self.back.get(m[0], m[0]), text)
# [/redactor]


# [links]
OUR_HOSTS = {"shop.example"}
LINK = re.compile(r"""(?:\w+:)?//([^\s/?#"'<>)\]]*)[^\s"'<>)\]]*|\bwww\.[^\s"'<>)\]]+""", re.IGNORECASE)


def without_links(text: str) -> str:
    """A link can carry data out, and an image does it without a click. Only our own addresses may stay."""
    # TODO step 5: replace every LINK with "[link removed]", unless its host m[1] is in OUR_HOSTS.
    return text
# [/links]


# [logs]
class SafeFormatter(logging.Formatter):
    """The last door before a log: covers the message, its arguments and the traceback."""

    def format(self, record: logging.LogRecord) -> str:
        return super().format(record)  # TODO step 5: redact the finished line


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
