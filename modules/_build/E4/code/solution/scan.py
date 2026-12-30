"""Looks for secrets in files, and with --personal for personal data too. Prints the place, never the value.

python scan.py .                          before you share a folder
python scan.py --personal traces log.txt  do our logs and traces hold personal data?

It reads files as they are now. An old version in git still holds what you have removed: use gitleaks for that.
A line with gitleaks:allow is skipped. The exit code is 1 if something was found."""
import argparse
import re
import sys
from collections.abc import Iterator
from pathlib import Path

from redact import PATTERNS, card_in, clean

SKIP = {".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}
SECRETS = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS key ID", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("secret in a setting", re.compile(r"""(?i)(?:secret|password|token|api_?key)["']?\s*[:=]\s*["']?[\w+/=-]{20,}""")),
]


def kinds_in(line: str, personal: bool) -> list[str]:
    line, found = clean(line), [name for name, pattern in SECRETS if pattern.search(line)]
    for kind, pattern in PATTERNS:
        if personal or kind == "KEY":
            found += [kind for m in pattern.finditer(line) if kind != "CARD" or card_in(m[0])][:1]
    return found


def files(paths: list[str]) -> Iterator[Path]:
    for name in paths:
        path = Path(name)
        if not path.exists():
            sys.exit(f"{name} does not exist")  # "nothing found" would be a lie
        yield from [path] if path.is_file() else (
            p for p in sorted(path.rglob("*")) if p.is_file() and not SKIP & set(p.relative_to(path).parts))


def scan(paths: list[str], personal: bool = False) -> tuple[list[str], int]:
    """What was found, and the number of files that were read."""
    found, count = [], 0
    for path in files(paths):
        count += 1
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if "gitleaks:allow" not in line:
                found += [f"{path}:{number}: {kind}" for kind in kinds_in(line, personal)]
    return found, count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--personal", action="store_true", help="also e-mail addresses, phone and card numbers")
    args = parser.parse_args()
    found, count = scan(args.paths, args.personal)
    print("\n".join([*found, f"{len(found)} found in {count} files"]))
    sys.exit(1 if found else 0)
