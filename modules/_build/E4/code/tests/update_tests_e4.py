"""One test of an earlier module says that nobody may name Haiku. Since E4, a prompt version may. This changes the test.

python update_tests_e4.py path/to/tests_f3

Running it twice is harmless."""
import sys
from pathlib import Path

NAME, START = "test_route.py", "def test_a_model_outside_the_route_is_refused"
OLD, NEW = "claude-haiku-5-5", "claude-fable-5-2"


def main(folder: Path) -> None:
    path = folder / NAME
    if not path.exists():
        return print(f"{NAME}: not here, nothing to change")
    text = path.read_text(encoding="utf-8")
    if text.count(START) != 1:
        sys.exit(f"{NAME}: this test is not there once, so the file was not changed:\n{START}")
    begin = text.index(START)
    end = text.find("\n\n\n", begin) if "\n\n\n" in text[begin:] else len(text)
    test = text[begin:end]
    path.write_text(text[:begin] + test.replace(OLD, NEW) + text[end:], encoding="utf-8")
    print(f"{NAME}: {test.count(OLD)} changes")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
