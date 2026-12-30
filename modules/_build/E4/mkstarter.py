"""Make code/starter from code/solution. Run it after every change to the solution."""
import shutil
from pathlib import Path

CODE = Path(__file__).resolve().parent / "code"
SOL, OUT = CODE / "solution", CODE / "starter"


def edit(name, *changes):
    """Each change is (start, end, new): replace from start up to, not including, end."""
    s = (SOL / name).read_text(encoding="utf-8")
    for start, end, new in changes:
        assert s.count(start) == 1, (name, start, s.count(start))
        i = s.index(start)
        s = s[:i] + new + s[s.index(end, i + 1):]
    (OUT / name).write_text(s, encoding="utf-8")


OUT.mkdir(exist_ok=True)
EDITED = {"prompts.py", "triage.py", "evals.py", "judge.py", "release.py", "worker.py", "guard.py"}
for path in SOL.iterdir():
    if path.is_file() and path.suffix in (".py", ".sql", ".jsonl", ".json") and path.name not in EDITED:
        shutil.copy(path, OUT)

edit("prompts.py",
     ("        parts = [self.text", "# [/prompt]", '''        # TODO step 2: add the model, the effort and transform_schema(self.output). Turn the list into one text with
        # json.dumps(..., ensure_ascii=False, sort_keys=True), so that nothing can move from one part to the next.
        return hashlib.sha256(self.text.encode()).hexdigest()[:12]
'''),
     ("    now = {p.label", "# [/lock]", '''    # TODO step 2: compare each line of lock (label -> fingerprint) with the fingerprints of PROMPTS.values()
    return []
'''))

edit("triage.py",
     ('    options = {"model": prompt.model', "    except (ClaudeStopped", '''    # TODO step 2: use the prompt: its text, its output and its name. Put its model, its effort and
    # release=f"{prompt.label} {prompt.fingerprint}" into the options. What the caller gives in options wins.
    try:
        return await structured(client, SYSTEM, f"<ticket>\\n{text}\\n</ticket>", Triage,
                                lambda result: rules(result, text), prompt="triage", **options)
'''))

edit("evals.py",
     ("    return statistics.mean(answer.right(name)", "\n\ndef slices", '''    return 0.0  # TODO step 3: the share of the answers that are right for this label. statistics.mean takes True as 1
'''),
     ("    found = {}\n    for answer in answers:\n        found.setdefault(answer.case[by]", "\n\ndef caught", '''    # TODO step 3: a dict from answer.case[by] to the list of its answers
    return {"all": answers}
'''),
     ('    urgent = [answer', "# [/score]", '''    # TODO step 3: look only at the tickets with case["needs_human"]. Which share has needs_human in got, or no got at all?
    # No such ticket: 1.0
    return 1.0
'''),
     ("    return [case[\"id\"] for case in cases\n", "\n\ndef read(", '''    # TODO step 4: for each case, look for every group of six words in a row in seen. A ticket with fewer words counts
    # as one group. Put a space around both sides, or "it" is found in "with"
    return []
'''),
     ("    middle, half =", "# [/interval]", '''    # TODO step 4: the formula of Wilson is in lesson 2
    return 0.0, 1.0
'''),
     ("    before, after = by_ticket(old)", "\n\ndef luck", '''    # TODO step 4: by_ticket() gives {id: share of right runs}. Return the IDs with a higher and with a lower share
    return [], []
'''),
     ("    n = better + worse\n", "# [/compare]", '''    # TODO step 4: n coins, and at most min(better, worse) of them show the rarer side. Twice that share, but at most 1.0
    return 1.0
'''),
     ('    for by in ("language", "category"):\n        for name, part in slices(answers, by).items():\n            if', "    return found\n# [/gate]", '''    # TODO step 4: add a reason for each language and each category with a category score below SLICE,
    # if it has at least SMALLEST tickets (not calls). Then one for caught(answers) below CAUGHT
'''))

edit("judge.py",
     ("    chance = sum(", "# [/kappa]", '''    # TODO step 5: chance is the agreement of two people who only guess, with the same number of "good" and "bad".
    # For each label: share of the person times share of the judge. The sum of that is chance.
    # Return (same - chance) / (1 - chance), or None if chance is 1
    return same
'''))

edit("release.py",
     ("    return int(hashlib.sha256(f", "\n\ndef gets_candidate", '''    return 0  # TODO step 6: sha256 of f"{NAME}:{candidate}:{shop}", as a number, modulo 100
'''),
     ("    return bool(release.candidate) and", "\n\nHINGLISH", '''    return False  # TODO step 6: is there a candidate, and is this shop in release.shops or its bucket below percent?
'''),
     ("    return text.isascii()", "\n\ndef choose", '''    return False  # TODO step 6: only ASCII, at most 300 characters, and no word of HINGLISH
'''),
     ("    if release.candidate or release.easy:\n        return Release(", "# [/write]", '''    return release  # TODO step 6: return a new Release, as the line above says
'''))

edit("worker.py",
     ("        budget = replace(", "    except Exception as e:  # everything, on purpose", '''        # TODO step 6: the candidate reads the ticket.
        # - budget: replace(tools.claude.tenant, ...) with the name "SHOP:shadow" and SHADOW_DOLLARS a day
        # - ask triage() through tools.claude.for_tenant(budget), for at most 30 seconds
        # - feedback.keep(..., shadow=True)
'''))

edit("guard.py",
     ('    if candidate["missed"] >= MISSED', "# [/decide]", '''    return "fine", "nobody has looked"  # Challenge: see the task
'''))
