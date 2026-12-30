"""How good is the mock? This file decides it. New in E4.

For a ticket of golden.jsonl, the mock reads the right labels from that file, and then makes mistakes on purpose.
How many depends on the prompt, the model, the language and luck. EVERY NUMBER IN HERE IS INVENTED. The scores
show how an eval works. They say nothing about the real Claude.

The same question gets the same answers in the same order after each start, so that the lab has one expected output."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

RIGHT = {}
if (golden := Path(__file__).with_name("golden.jsonl")).exists():
    RIGHT = {case["text"]: case for case in map(json.loads, golden.read_text(encoding="utf-8").splitlines())}

# How much goes wrong: the larger the number, the more tickets are hit.
MODELS = {"claude-opus-5-6": 0.11, "claude-sonnet-5-6": 0.12, "claude-haiku-5-5": 0.14}
LANGUAGES = {  # on top of it: (without, with the sentence about languages in the prompt)
    "claude-opus-5-6": {"hi": (0.02, 0.0), "bn": (0.20, 0.0), "hinglish": (0.05, 0.0)},
    "claude-sonnet-5-6": {"hi": (0.03, 0.0), "bn": (0.33, 0.04), "hinglish": (0.08, 0.02)},
    "claude-haiku-5-5": {"hi": (0.20, 0.10), "bn": (0.50, 0.42), "hinglish": (0.40, 0.32)}}
SECONDS = {"claude-opus-5-6": 0.09, "claude-sonnet-5-6": 0.06, "claude-haiku-5-5": 0.02}
NEXT = {"billing": "other", "technical": "other", "account": "technical", "other": "billing"}
asked = Counter()


def number(*parts) -> float:
    """From 0 to 1. Looks random, and is the same each time. 238 was chosen because it shows all effects of the module."""
    return int(hashlib.sha256("|".join(map(str, (238, *parts))).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def seconds(ticket: str, model: str) -> float:
    return SECONDS.get(model, 0) if ticket in RIGHT else 0


def labels(ticket: str, system: str, model: str) -> dict | None:
    """category, priority and needs_human. None: not one of our test tickets."""
    case = RIGHT.get(ticket)
    if case is None:
        return None
    asked[ticket, system, model] += 1
    hard = number("hard", ticket)  # the same tickets are hard for every model
    luck = number("luck", ticket, system, model, asked[ticket, system, model])  # another answer each time
    trouble = MODELS[model] + LANGUAGES[model].get(case["language"], (0, 0))["any language" in system or "all languages" in system]
    values = {name: case[name] for name in ("category", "priority", "needs_human")}
    if 0.8 * hard + 0.2 * luck > 1 - trouble:
        kind = number("kind", ticket)
        if kind < 0.6:
            values["category"] = NEXT[case["category"]]
        elif kind < 0.8:
            values["priority"] = {1: 2, 2: 3, 3: 2, 4: 3}[case["priority"]]
        else:
            values["needs_human"] = not case["needs_human"]
    if "asks for a person" not in system and "account" not in ticket.lower():
        values["needs_human"] = values["priority"] == 1  # nobody has told it when a person is needed
    if "danger" not in system:
        values["priority"] = max(2, values["priority"])
    if values["needs_human"] and values["priority"] == 4:
        values["priority"] = 3  # our rules would refuse 4
    return values


def verdict(shown: dict, system: str) -> dict:
    """The judge. With a vague rubric, it likes everything that is not rude. With a clear one, it compares the numbers."""
    reply, facts = shown["reply"], shown["facts"]
    if "facts" not in system:
        good = not reply.startswith("Read ")
        return {"reason": "The reply is friendly." if good else "The reply is rude.", "verdict": "good" if good else "bad"}
    new = set(re.findall(r"\d+", reply)) - set(re.findall(r"\d+", facts))
    done = re.search(r"on its way|we have cancelled|send the money", reply)
    if new or done:
        return {"reason": f"Not in the facts: {', '.join(sorted(new)) or done[0]}", "verdict": "bad"}
    return {"reason": "Everything is in the facts.", "verdict": "unknown" if "unknown" in facts else "good"}
