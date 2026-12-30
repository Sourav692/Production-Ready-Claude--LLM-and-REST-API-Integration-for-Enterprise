"""Average cost for each ticket, from the log of the app: python cost_report.py app.log 10"""
import re
import sys
from pathlib import Path


def report(text: str, tickets: int) -> str:
    costs = re.findall(r"^claude .*\bcost=(\S+)", text, re.M)
    known = [float(c.removeprefix("$")) for c in costs if c.startswith("$")]
    line = f"{len(costs)} calls, ${sum(known):.4f} in total, ${sum(known) / tickets:.5f} for each ticket"
    unknown = len(costs) - len(known)
    return line + (f". TOO LOW: {unknown} calls have no known cost" if unknown else "")


if __name__ == "__main__":
    print(report(Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace"), int(sys.argv[2])))
