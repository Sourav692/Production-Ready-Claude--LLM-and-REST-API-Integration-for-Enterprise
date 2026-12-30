"""Is DESIGN.md ready for a critical reader? This checks the form. Only a person can check the thinking.

python check_design.py DESIGN.md"""
import re
import sys
from pathlib import Path

SECTIONS = ["Problem", "Constraints", "Architecture", "Decisions", "Numbers", "Failures", "Not tested", "Ten times the load"]
MOST_WORDS = 1_100  # about two pages
DRILLS = ["outage", "slow", "webhook", "crash", "rollback"]


# [design]
def problems(text: str) -> list[str]:
    parts = dict(re.findall(r"^## (.+?)\n(.*?)(?=^## |\Z)", text, re.M | re.S))
    found = [f"no section: {name}" for name in SECTIONS if not parts.get(name, "").strip()]
    prose = re.sub(r"```.*?```", "", text, flags=re.S)  # a diagram is not prose
    if (words := len(prose.split())) > MOST_WORDS:
        found.append(f"{words} words, at most {MOST_WORDS}")
    if "TODO" in text:
        found.append("there is still a TODO")
    if "```mermaid" not in parts.get("Architecture", ""):
        found.append("no diagram in Architecture")
    if (rejected := parts.get("Decisions", "").count("Not chosen:")) < 3:
        found.append(f'{rejected} times "Not chosen:" in Decisions, at least 3')
    if not re.search(r"\d", parts.get("Numbers", "")):
        found.append("no number in Numbers")
    return found + [f"no proof for {name}" for name in DRILLS if f"evidence/{name}.txt" not in parts.get("Failures", "")]
# [/design]


if __name__ == "__main__":
    wrong = problems(Path(sys.argv[1] if sys.argv[1:] else "DESIGN.md").read_text(encoding="utf-8"))
    print("\n".join(wrong) or "The form is right. Now give it to somebody who disagrees with you.")
    sys.exit(bool(wrong))
