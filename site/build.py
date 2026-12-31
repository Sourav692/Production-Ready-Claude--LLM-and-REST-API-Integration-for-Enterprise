"""Builds the website in docs/ from the theory in modules/Level */*/<ID>_Production_Ready.html.
GitHub Pages serves that folder. Titles, leads and interactive diagrams come from modules/_build/<ID>/.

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
HANDS_ON = {"lab", "break", "challenge", "solutions", "project", "review", "recommended-hands-on-learning-sequence"}  # these stay on GitHub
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


def quiz(text: str) -> str:
    """F4 has its own quiz markup. This is the one that site.js grades."""
    text = re.sub(r'<div id="quiz" class="widget">.*?(?=<fieldset)', '<div id="quiz">', text, flags=re.S)
    text = re.sub(r"<fieldset data-right", '<fieldset class="q" data-right', text)
    text = re.sub(r'<p class="feedback" hidden>\s*', '<p class="why" hidden aria-live="polite"><strong></strong> ', text)
    return re.sub(r'(.*</fieldset>).*?</div>', r'\1<p class="score" role="status"></p><button type="button" class="btn" id="quiz-reset">Clear my answers</button></div>', text, count=1, flags=re.S)


def normal(b, main: str) -> str:
    """F4 was written in another tool. Give it the structure and the markup of the other lessons."""
    main = re.sub(r'<pre class="(\w+)"><code>(.*?)</code></pre>', lambda m: b.code_html(html.unescape(m[2]), m[1]), main, flags=re.S)
    main = re.sub(r'<summary>\s*<ol(?: start="(\d+)")?[^>]*>\s*<li>(.*?)\s*</li>\s*</ol>\s*</summary>', lambda m: f"<summary>{m[1] or 1}. {m[2]}</summary>", main, flags=re.S)
    main = re.sub(r'<img alt="([^"]*)" src="data:[^"]*">', r'<img alt="\1" loading="lazy">', main)
    main = re.sub(r'data-diagram="(\d+)">\s*<img ', r'data-diagram="\1"><img src="assets/f4/diagram-\1.jpg" ', main)
    main = re.sub(r'<p class="note">\s*The original prompts are preserved.*?</p>', "", main, flags=re.S)
    main = re.sub(r"Added gap(?: \d+ —|:) ", "", main).replace("Complete original F4", "Complete F4")
    out = []
    for part in re.split(r"(?=<h2 )", main)[1:]:
        head, *rest = re.split(r"(?=<h3 )", part)
        pid, title, body = re.match(r'<h2 id="([^"]+)">(.*?)</h2>(.*)', head, re.S).groups()
        out.append(f'<h2 class="part-heading" id="{pid}">{title}</h2>' + (f'<div class="part-text">{body}</div>' if body.strip() else ""))
        for chunk in rest:
            sid, name, body = re.match(r'<h3 id="([^"]+)">(.*?)</h3>(.*)', chunk, re.S).groups()
            out.append(f'<section id="{sid}" aria-labelledby="{sid}-h"><h3 class="section-heading" id="{sid}-h">{name}</h3>{body}</section>')
    return quiz("\n".join(out))


def tidy(b, text: str, url: str) -> str:
    """The markup of the lesson pages, adapted to the site."""
    text = re.sub(r'<label class="mark">.*?</label>', "", text, flags=re.S)
    text = re.sub(r"<tr>\s*<td><strong>Cost</strong></td>.*?</tr>\s*", "", text, flags=re.S)  # about the lab only
    text = re.sub(r'<figcaption><span>([^<]*)</span><button type="button" class="copy">Copy</button></figcaption><pre tabindex="0"><code class="language-(\w+)">(.*?)</code></pre></figure>',
                  lambda m: b.code_html(html.unescape(m[3]), m[2], html.unescape(m[1])).removeprefix('<figure class="code">'), text, flags=re.S)
    text = re.sub(r'(?<!aria-label="Table">)<table>(.*?)</table>', r'<div class="scroll" tabindex="0" role="region" aria-label="Table"><table>\1</table></div>', text, flags=re.S)
    text = re.sub(r'href="#(?:break|challenge|solutions|project|review)"', 'href="#lab"', text)
    text = re.sub(r'href="\w+_Production_Ready_assets/(\w+\.py)"', lambda m: f'href="{url.replace("/tree/", "/blob/")}/solution/{m[1]}"', text)
    return b.mermaid.grade(re.sub(r'href="\w+_code\.zip"', f'href="{url}"', text))


def parts_of(b, main: str, url: str) -> list:
    """[(part ID, part title, text before its first section, [(section ID, title, body)])]"""
    out = []
    for part in re.split(r'(?=<h2 class="part-heading")', main)[1:]:
        pid, title, rest = re.match(r'<h2 class="part-heading" id="([^"]+)">(.*?)</h2>(.*)', part, re.S).groups()
        found = re.findall(r'<section[^>]*? id="([^"]+)"[^>]*>\s*<h3[^>]*>(.*?)</h3>(.*?)</section>', rest, re.S)
        assert len(found) == rest.count("<section"), (b.MOD, title)
        out.append((pid, title, tidy(b, rest.split("<section")[0], url), [(sid, name, tidy(b, body, url)) for sid, name, body in found]))
    return out


def titles(body: str, word: str) -> list[str]:
    return re.findall(rf"<h4[^>]*>{word} \d+\. (.*?)</h4>", body)


def lab_of(b, parts: list) -> tuple[list[str], list[str], str]:
    """Steps, failures and the challenge, as HTML."""
    found = {sid: body for _, _, _, secs in parts for sid, _, body in secs}
    if "lab" in found:
        return titles(found["lab"], "Step"), titles(found["break"], "Failure"), re.search(r"<p>.*?</p>", found["challenge"], re.S)[0]
    text = (b.SRC / "content.md").read_text()  # the F4 page has no lab of its own
    names = lambda word: [b.inline(x) for x in re.findall(rf"^### {word} \d+\. (.*?)(?: \{{#.*)?$", text, re.M)]
    extra = [name for _, _, _, secs in parts for sid, name, _ in secs if sid in ("schema-evolution", "financial-preconditions")]
    assert len(extra) == 2
    task = re.search(r"^## [^\n]*\{#challenge\}\n+(.*?)\n\n", text, re.M | re.S)[1]
    return names("Step") + extra, names("Failure"), b.md(re.sub(r"\]\(#[\w-]+\)", "](#lab)", task))


def lab_block(b, steps: list, broken: list, task: str, url: str) -> str:
    items = lambda xs: "".join(f"<li>{x}</li>" for x in xs)
    return f"""<section class="lab-field" id="lab" aria-labelledby="lab-h"><div class="container">
<div><h2 id="lab-h">The {b.MOD} lab is on GitHub</h2>
<p><a class="btn btn--primary" href="{url}">Open the {b.MOD} lab</a></p>
<p class="url"><a href="{url}">{esc(url.removeprefix("https://").replace("%20", " "))}</a></p></div>
<div><h3>You build it in {len(steps)} steps</h3><ol>{items(steps)}</ol></div>
<div><h3>Then you break it</h3><ul>{items(broken)}</ul><h3>And solve a challenge</h3>{task}</div>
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
    folder = f"labs/{b.OUT.parent.name}/{b.OUT.name}/{mod}_code"
    assert (ROOT / folder).is_dir(), folder
    url = f"{REPO}/tree/main/{quote(folder)}"
    source = (b.OUT / f"{mod}_Production_Ready.html").read_text()
    main, scripts = re.search(r"<main[^>]*>(.*)</main>", source, re.S)[1], (b.SRC / "diagrams.js").read_text()
    if mod == "F4":
        main = normal(b, main)
        scripts = re.search(r"<script>(.*?)function grade", source, re.S)[1] + "})();\n"  # its three simulators
        shutil.copytree(b.OUT / "F4_Production_Ready_assets", DOCS / "assets/f4", ignore=shutil.ignore_patterns("*.py"))
    parts = parts_of(b, main, url)
    lab = lab_of(b, parts)
    toc, body = [], []
    for pid, title, text, secs in parts:
        shown = [(sid, name if mod == "F4" else re.sub(r"^\d+\. ", "", name), re.sub(r"<h4>Commands</h4>.*?(?=<h4|\Z)", "", part, flags=re.S) if sid == "summary" else part)
                 for sid, name, part in secs if sid not in HANDS_ON]
        if secs and not shown:
            text = f'<p>This part is practice, so it is on GitHub: {len(lab[0])} steps, {len(lab[1])} failures to cause on purpose and a challenge. <a href="#lab">See what the {mod} lab contains</a>.</p>'
        toc.append(f'<li><a class="part" href="#{pid}">{title}</a>' + (f'<ol>{"".join(f"""<li><a href="#{sid}">{name}</a></li>""" for sid, name, _ in shown)}</ol>' if shown else "") + "</li>")
        body.append(f'<h2 class="part-heading" id="{pid}">{title}</h2>\n{text}' + "\n".join(
            f'<section id="{sid}" aria-labelledby="{sid}-h"><h3 class="section-heading" id="{sid}-h">{name}</h3>\n{part}</section>' for sid, name, part in shown))
    toc, body = "".join(toc) + '<li><a class="part" href="#lab">Lab on GitHub</a></li>', "\n".join(body)
    near = "".join(f'<a href="{m.lower()}.html"><span>{word}</span><b>{m}. {esc(names[m])}</b></a>' if m else "<span></span>"
                   for word, m in (("Previous", IDS[n - 1] if n else None), ("Next", IDS[n + 1] if n + 1 < len(IDS) else None)))
    content = f"""<div class="intro container"><div><h1>{mod}. {esc(b.data.TITLE)}</h1><p class="lead">{esc(b.data.LEAD)}</p></div>
<p class="without">{esc(WITHOUT[mod])}</p></div>
<div class="container"><figure class="map" data-map="level-{level}" data-step="{int(mod[1]) - 1}"><figcaption>{mod} in level {level}, {level_name.lower()}</figcaption></figure></div>
<div class="reader container"><details class="toc" open><summary>In this module</summary><nav aria-label="In this module"><ol>{toc}</ol></nav></details>
<article>{body}</article></div>
{lab_block(b, *lab, url)}
<nav class="near container" aria-label="Other modules">{near}</nav>"""
    return page(f"{mod}. {b.data.TITLE} | ResolveDesk", b.data.LEAD, content, f"{mod.lower()}.html", f"\n<script>\n{scripts}</script>")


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
