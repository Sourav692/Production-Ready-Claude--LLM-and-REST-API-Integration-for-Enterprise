"""Builds the website in docs/ from the theory in modules/_build/. GitHub Pages serves that folder.

python site/build.py          needs: pip install markdown pygments"""
import html
import importlib.util
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DOCS = ROOT / "docs"
REPO = "https://github.com/Sourav692/Production-Ready-Claude--LLM-and-REST-API-Integration-for-Enterprise"
SITE = "https://sourav692.github.io/Production-Ready-Claude--LLM-and-REST-API-Integration-for-Enterprise/"
LEVELS = [("1", "Fundamental", "F", 6), ("2", "Intermediate", "I", 8), ("3", "Expert", "E", 6)]
IDS = [f"{letter}{n}" for _, _, letter, count in LEVELS for n in range(1, count + 1)]
HANDS_ON = {"lab", "break", "challenge", "solutions", "project", "review"}  # these stay on GitHub
esc = html.escape

MAPS = re.search(r"const MAPS = \[[\s\S]*?\n\];", (ROOT / "COURSE_MAP.html").read_text())[0]
WITHOUT = dict(re.findall(r'\{ t: "([FIE]\d) [^"]*", s: \["([^"]+)"', MAPS))


def lesson(mod: str):
    """The parser of the lessons, loaded for one module."""
    sys.argv = ["build.py", mod]
    spec = importlib.util.spec_from_file_location(f"lesson_{mod}", ROOT / "modules/_build/build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sections(text: str) -> dict[str, tuple[str, str]]:
    parts = re.split(r"^(?=## )", text.strip("\n"), flags=re.M)[1:]
    return {m[2]: (m[1], part.split("\n", 1)[1]) for part in parts if (m := re.match(r"## (.*?) \{#([\w-]+)\}", part))}


def theory(sid: str, body: str) -> str:
    if sid == "overview":  # the cost is about the lab only
        body = re.sub(r"^\| \*\*Cost\*\* \|.*\n", "", body, flags=re.M)
    if sid == "summary":
        body = re.sub(r"^### Commands\n[\s\S]*?(?=^### |\Z)", "", body, flags=re.M)
    return re.sub(r"\]\(#(?:break|challenge|solutions|project|review)\)", "](#lab)", body)


def titles(body: str, word: str) -> list[str]:
    return [t for t in re.findall(rf"^### {word} \d+\. (.*?)(?: \{{#.*)?$", body, re.M)]


def lab_block(b, parts: dict, url: str) -> str:
    steps = "".join(f"<li>{b.inline(t)}</li>" for t in titles(parts["lab"][1], "Step"))
    broken = "".join(f"<li>{b.inline(t)}</li>" for t in titles(parts["break"][1], "Failure"))
    task = next(p for p in re.split(r"\n\s*\n", parts["challenge"][1].strip()) if not p.startswith(("@@", "```", "|", "#")))
    task = re.sub(r"\]\(#[\w-]+\)", "](#lab)", task)
    return f"""<section class="lab-field" id="lab" aria-labelledby="lab-h"><div class="container">
<div><h2 id="lab-h">The {b.MOD} lab is on GitHub</h2>
<p><a class="btn btn--primary" href="{url}">Open the {b.MOD} lab</a></p>
<p class="url"><a href="{url}">{esc(url.removeprefix("https://").replace("%20", " "))}</a></p></div>
<div><h3>You build it in {len(titles(parts["lab"][1], "Step"))} steps</h3><ol>{steps}</ol></div>
<div><h3>Then you break it</h3><ul>{broken}</ul><h3>And solve a challenge</h3>{b.md(task)}</div>
</div></section>"""


def page(title: str, description: str, body: str, path: str, script: str = "") -> str:
    levels = "".join(f'<a href="index.html#level-{n}">Level {n}</a>' for n, *_ in LEVELS)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<link rel="canonical" href="{SITE}{path}">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1 1'%3E%3Cpath fill='%23d9261c' d='M0 0h1v1H0z'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono&family=Radio+Canada+Big:wght@400;700&family=Radio+Canada:wght@400;500;600&display=swap">
<link rel="stylesheet" href="assets/site.css">
</head>
<body>
<a class="skip" href="#main">Skip to the content</a>
<header class="top container"><a class="wordmark" href="index.html"><span>ResolveDesk</span><span class="thin">Claude course</span></a>
<nav aria-label="Site">{levels}<a href="{REPO}">GitHub</a></nav></header>
<main id="main">
{body}
</main>
<footer class="foot container"><a class="wordmark" href="index.html"><span>ResolveDesk</span><span class="thin">Claude course</span></a>
<p>All shops, people, orders and incidents in the lessons are invented.</p>
<nav aria-label="Footer">{levels}<a href="{REPO}">Repository</a></nav></footer>
<script src="assets/site.js"></script>{script}
</body>
</html>
"""


def module_page(mod: str, b, names: dict) -> str:
    n = IDS.index(mod)
    level, level_name, *_ = next(x for x in LEVELS if x[2] == mod[0])
    parts = sections((b.SRC / "content.md").read_text())
    folder = f"labs/{b.OUT.parent.name}/{b.OUT.name}/{mod}_code"
    assert (ROOT / folder).is_dir(), folder
    shown = {sid: v for sid, v in parts.items() if sid not in HANDS_ON}
    toc = "".join(f'<li><a href="#{sid}">{esc(head)}</a></li>' for sid, (head, _) in shown.items()) + '<li><a href="#lab">Lab on GitHub</a></li>'
    body = "\n".join(f'<section id="{sid}" aria-labelledby="{sid}-h"><h2 id="{sid}-h">{esc(head)}</h2>\n{b.to_html(b.parse(theory(sid, text).split(chr(10))))}</section>'
                     for sid, (head, text) in shown.items())
    near = "".join(f'<a href="{m.lower()}.html"><span>{word}</span><b>{m}. {esc(names[m])}</b></a>' if m else "<span></span>"
                   for word, m in (("Previous", IDS[n - 1] if n else None), ("Next", IDS[n + 1] if n + 1 < len(IDS) else None)))
    content = f"""<div class="intro container"><div><h1>{mod}. {esc(b.data.TITLE)}</h1><p class="lead">{esc(b.data.LEAD)}</p></div>
<p class="without">{esc(WITHOUT[mod])}</p></div>
<div class="container"><figure class="map" data-map="level-{level}" data-step="{int(mod[1]) - 1}"><figcaption>{mod} in level {level}, {level_name.lower()}</figcaption></figure></div>
<div class="reader container"><details class="toc" open><summary>In this module</summary><nav aria-label="In this module"><ol>{toc}</ol></nav></details>
<article>{body}</article></div>
{lab_block(b, parts, f"{REPO}/tree/main/{quote(folder)}")}
<nav class="near container" aria-label="Other modules">{near}</nav>"""
    return page(f"{mod}. {b.data.TITLE} | ResolveDesk", b.data.LEAD, content, f"{mod.lower()}.html", f"\n<script>\n{(b.SRC / 'diagrams.js').read_text()}</script>")


def home(names: dict) -> str:
    maps = re.findall(r'id: "([\w-]+)", h: \d+, title: "([^"]+)",\s+text: "([^"]+)"', MAPS)
    blocks = []
    for (sid, title, text), (_, _, letter, count) in zip(maps[1:], LEVELS):
        rows = "".join(f'<li><a href="{m.lower()}.html" data-i="{k}"><b class="id">{m}</b><span><b>{esc(names[m])}</b> {esc(WITHOUT[m])}</span></a></li>'
                       for k, m in enumerate(f"{letter}{n}" for n in range(1, count + 1)))
        blocks.append(f'<section class="level container" id="{sid}"><h2>{esc(title)}</h2><p class="lead">{esc(text)}</p>\n'
                      f'<figure class="map" data-map="{sid}"></figure>\n<ul class="index" data-steps="{sid}">{rows}</ul></section>')
    body = f"""<div class="hero"><div class="container"><h1>Connect Claude to real company systems</h1>
<div><p class="lead">Twenty modules of theory, built around one support assistant.</p>
<p><a class="btn btn--primary" href="f1.html">Start with F1</a> <a class="btn btn--secondary" href="{REPO}/tree/main/labs">Labs on GitHub</a></p></div></div></div>
<section class="system container"><h2 class="visually-hidden">The whole system</h2><figure class="map" data-map="system"></figure>
<div class="versions" data-steps="system"><button type="button" data-i="0"><b>Version 1</b> Modules F1 to F6. One service that calls Claude, checks the JSON and reads receipts.</button><button type="button" data-i="1"><b>Version 2</b> Modules I1 to I8. Claude uses tools, tickets survive a crash, and each refund is paid once.</button><button type="button" data-i="2"><b>Version 3</b> Modules E1 to E6. Several shops, a budget for each, and evidence that it holds under load.</button></div></section>
{chr(10).join(blocks)}
<section class="practice"><div class="container"><h2>Theory here, practice on GitHub</h2><div><p>Each module explains the ideas, walks through the finished code and ends with interview questions and a quiz.</p><p>Its lab has starter code, a solution and tests. Labs run on your laptop against mocks, so they cost nothing.</p><p><a href="{REPO}/tree/main/labs">Browse all labs</a></p></div></div></section>"""
    return page("ResolveDesk: connect Claude to real company systems", "Twenty modules of theory on connecting Claude to company systems: tools, idempotency, reliability, security, evals and load. With diagrams, quizzes and labs on GitHub.", body, "")


lessons = {mod: lesson(mod) for mod in IDS}
names = {mod: b.data.TITLE for mod, b in lessons.items()}
shutil.rmtree(DOCS / "assets", ignore_errors=True)
(DOCS / "assets").mkdir(parents=True)
(DOCS / ".nojekyll").touch()
style, tokens, base = ((HERE / f).read_text() for f in ("site.css", "tokens.css", "base.css"))
style += (ROOT / "modules/_build/diagram.css").read_text()
(DOCS / "assets/site.css").write_text(style.replace('@import url("./tokens.css");', tokens).replace('@import url("./base.css");', base))
(DOCS / "assets/site.js").write_text((HERE / "site.js").read_text().replace("/* MAPS */", MAPS))
(DOCS / "index.html").write_text(home(names))
for mod, b in lessons.items():
    (DOCS / f"{mod.lower()}.html").write_text(module_page(mod, b, names))
print(f"{len(IDS) + 1} pages in {DOCS}")
