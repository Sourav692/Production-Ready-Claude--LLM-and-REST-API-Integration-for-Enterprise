"""Build modules/Level <N> - <Level>/<ID>- <Title>/ (HTML, Markdown, ZIP) from modules/_build/<ID>/.

Run from anywhere: python modules/_build/build.py F1
Build an alternate edition: python modules/_build/build.py F4 --beginner
Needs: pip install markdown pygments"""
import base64
import html
import importlib.util
import json
import re
import sys
import textwrap
import zipfile
from pathlib import Path

import markdown
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mermaid  # noqa: E402

MOD = sys.argv[1]
SRC = HERE / MOD
OUT = next(HERE.parent.glob(f"Level */{MOD}- *"))  # a new module needs its folder first
spec = importlib.util.spec_from_file_location("data", SRC / "data.py")
data = importlib.util.module_from_spec(spec)
spec.loader.exec_module(data)

MARK = re.compile(r"^ *# \[/?\w+\]\n", re.M)
esc = html.escape


def source(ref: str) -> str:
    path, _, block = ref.partition("#")
    text = (SRC / "code" / path).read_text()
    if block:
        text = textwrap.dedent(re.search(rf"^ *# \[{block}\]\n(.*?)^ *# \[/{block}\]\n", text, re.M | re.S)[1])
    return MARK.sub("", text).strip("\n")


def parse(lines: list[str]) -> list[tuple]:
    """Split the source into (kind, argument, content) blocks."""
    out, prose, i = [], [], 0

    def flush():
        if any(x.strip() for x in prose):
            out.append(("prose", "", "\n".join(prose)))
        prose.clear()

    def until_end(i):
        depth, body = 1, []
        while True:
            i += 1
            if re.match(r"@@(hide|curl|shell|checklist)\b", lines[i]):
                depth += 1
            elif lines[i] == "@@end":
                depth -= 1
                if depth == 0:
                    return i, body
            body.append(lines[i])

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            body = []
            i += 1
            while lines[i] != "```":
                body.append(lines[i])
                i += 1
            out.append(("fence", line[3:], "\n".join(body)))
        elif m := re.match(r"@@(hide|curl|shell|checklist)\b ?(.*)", line):
            flush()
            i, body = until_end(i)
            out.append((m[1], m[2], body))
        elif m := re.match(r"@@(code|diagram|interview|quiz)\b ?(.*)", line):
            flush()
            out.append((m[1], m[2], ""))
        else:
            prose.append(line)
        i += 1
    flush()
    return out


def shells(kind: str, body: list[str]) -> tuple[str, str]:
    if kind == "curl":
        cmd = "\n".join(body)
        return cmd, re.sub(r"^curl ", "curl.exe ", cmd, flags=re.M)
    cut = body.index("@@windows")
    return "\n".join(body[:cut]), "\n".join(body[cut + 1:])


def fence_info(info: str) -> tuple[str, str]:
    m = re.match(r'(\w*)(?: title="(.*)")?', info)
    return m[1] or "text", m[2] or ""


# --- Markdown -----------------------------------------------------------
def to_md(blocks) -> str:
    out = []
    for kind, arg, body in blocks:
        if kind == "prose":
            out.append(re.sub(r"^(##.*?) \{#([\w-]+)\}$", r'<a id="\2"></a>\n\n\1', body, flags=re.M))
        elif kind == "fence":
            lang, title = fence_info(arg)
            out.append((f"**{title}**\n\n" if title else "") + f"```{lang}\n{body}\n```")
        elif kind in ("curl", "shell"):
            mac, win = shells(kind, body)
            out.append(f"macOS or Linux:\n\n```bash\n{mac}\n```\n\nWindows PowerShell:\n\n```powershell\n{win}\n```")
        elif kind == "code":
            out.append(f"**{arg.partition('#')[0]}**\n\n```python\n{source(arg)}\n```")
        elif kind == "hide":
            out.append(f"<details>\n<summary>{esc(arg, False)}</summary>\n\n{to_md(parse(body))}\n\n</details>")
        elif kind == "checklist":
            out.append("\n".join(f"- [ ] {x}" for x in body))
        elif kind == "diagram":
            out.append(data.MD_DIAGRAMS[arg])
        elif kind == "interview":
            for n, (level, q, a, f, fa, weak, why) in enumerate(data.INTERVIEW, 1):
                out.append(f"### {n}. {q}\n\nLevel: {level.lower()}\n\n<details>\n<summary>Show the answer</summary>\n\n"
                           f"**60-second answer:** {a}\n\n**Likely follow-up:** {f}\n\n{fa}\n\n"
                           f"**A weak answer:** {weak}\n\n{why}\n\n</details>")
        elif kind == "quiz":
            for n, (q, opts, right, why) in enumerate(data.QUIZ, 1):
                choices = "\n".join(f"- {'ABCD'[k]}. {o}" for k, o in enumerate(opts))
                out.append(f"**{n}. {q}**\n\n{choices}\n\n<details>\n<summary>Show the answer</summary>\n\n"
                           f"**{'ABCD'[right]}.** {why}\n\n</details>")
    return "\n\n".join(x.strip("\n") for x in out)


# --- HTML ---------------------------------------------------------------
def md(text: str) -> str:
    page = markdown.markdown(text, extensions=["tables", "attr_list", "sane_lists"])
    page = page.replace("<table>", '<div class="scroll" tabindex="0" role="region" aria-label="Table"><table>')
    page = mermaid.grade(page)
    return page.replace("</table>", "</table></div>").replace("<thead>\n<tr>\n<th></th>\n<th></th>\n</tr>\n</thead>\n", "")


def inline(text: str) -> str:
    return md(text).removeprefix("<p>").removesuffix("</p>")


def code_html(text: str, lang: str, title: str = "", extra: str = "") -> str:
    lexer = TextLexer() if lang == "text" else get_lexer_by_name(lang)
    body = highlight(text, lexer, HtmlFormatter(nowrap=True)).rstrip("\n")
    return (f'<figure class="code"{extra}><figcaption><span>{esc(title or lang)}</span>'
            f'<button type="button" class="copy">Copy</button></figcaption>'
            f'<pre tabindex="0"><code>{body}</code></pre></figure>')


def to_html(blocks) -> str:
    out = []
    for kind, arg, body in blocks:
        if kind == "prose":
            out.append(md(body))
        elif kind == "fence":
            lang, title = fence_info(arg)
            out.append(mermaid.draw(body) if lang == "mermaid" else code_html(body, lang, title))
        elif kind in ("curl", "shell"):
            mac, win = shells(kind, body)
            out.append('<div class="os">' + code_html(mac, "bash", "macOS or Linux", ' data-os="mac"')
                       + code_html(win, "powershell", "Windows PowerShell", ' data-os="win"') + "</div>")
        elif kind == "code":
            out.append(code_html(source(arg), "python", arg.partition("#")[0]))
        elif kind == "hide":
            out.append(f"<details><summary>{esc(arg)}</summary><div>{to_html(parse(body))}</div></details>")
        elif kind == "checklist":
            out.append('<ul class="checks">' + "".join(
                f'<li><label><input type="checkbox" data-save="done-{n}"> <span>{inline(x)}</span></label></li>'
                for n, x in enumerate(body)) + "</ul>")
        elif kind == "diagram":
            out.append((SRC / f"diagram_{arg}.html").read_text())
        elif kind == "interview":
            for n, (level, q, a, f, fa, weak, why) in enumerate(data.INTERVIEW, 1):
                out.append(f'<div class="qa"><h3>{n}. {inline(q)}</h3><p class="level">{level}</p>'
                           f"<details><summary>Show the answer</summary><div><h4>60-second answer</h4><p>{esc(a)}</p>"
                           f"<h4>Likely follow-up</h4><p><strong>{esc(f)}</strong> {esc(fa)}</p>"
                           f"<h4>A weak answer</h4><p>{esc(weak)}</p><p>{esc(why)}</p></div></details></div>")
        elif kind == "quiz":
            for n, (q, opts, right, why) in enumerate(data.QUIZ, 1):
                choices = "".join(f'<label><input type="radio" name="q{n}" value="{k}"> <span>{inline(o)}</span></label>'
                                  for k, o in enumerate(opts))
                out.append(f'<fieldset class="q" data-right="{right}"><legend>{n}. {inline(q)}</legend>{choices}'
                           f'<p class="why" hidden aria-live="polite"><strong></strong> {inline(why)}</p></fieldset>')
            out.append('<p class="score" role="status"></p><button type="button" class="btn" id="quiz-reset">Clear my answers</button>')
    return "\n".join(out)


def fonts() -> str:
    faces = [("Hanken Grotesk", "500 600", "hanken"), ("Newsreader", "400 600", "newsreader"), ("IBM Plex Mono", "400", "plexmono")]
    return "\n".join(
        f'@font-face {{ font-family: "{name}"; font-weight: {weight}; font-display: swap; '
        f'src: url(data:font/woff2;base64,{base64.b64encode((HERE / "fonts" / f"{file}.woff2").read_bytes()).decode()}) format("woff2"); }}'
        for name, weight, file in faces)


def build(beginner: bool = False) -> None:
    source_file = SRC / ("beginner.md" if beginner else "content.md")
    text = source_file.read_text().strip("\n")
    edition = f"{MOD}_beginner" if beginner else MOD
    heading = f"{data.TITLE} (beginner edition)" if beginner else data.TITLE
    lead = text.split("\n\n", 1)[0] if beginner else data.LEAD
    title = f"{MOD}. {heading}"
    parts = re.split(r"^(?=## )", text, flags=re.M)[1:]
    heads = [re.match(r"## (.*?) \{#([\w-]+)\}", p).groups() for p in parts]

    toc = "\n".join(f"- [{h}](#{i})" for h, i in heads)
    lesson = "\n".join(parts) if beginner else text
    (OUT / f"{edition}.md").write_text(f"# {title}\n\n{lead}\n\n## Contents\n\n{toc}\n\n" + to_md(parse(lesson.split("\n"))) + "\n")

    sections = []
    for part, (head, sid) in zip(parts, heads):
        body = to_html(parse(part.split("\n")[1:]))
        sections.append(f'<section id="{sid}" aria-labelledby="{sid}-h"><h2 id="{sid}-h">{esc(head)}</h2>\n{body}\n'
                        f'<label class="mark"><input type="checkbox" data-save="sec-{sid}" data-section="{sid}"> <span>I have finished this section</span></label></section>')
    nav = "".join(f'<li><a href="#{i}">{esc(h)}</a></li>' for h, i in heads)
    page = (HERE / "page.html").read_text()
    for key, value in {"CSS": (HERE / "page.css").read_text() + (HERE / "diagram.css").read_text(), "FONTS": fonts(), "TITLE": esc(title), "H1": esc(heading),
                       "LEAD": esc(lead), "NAV": nav, "MAIN": "\n".join(sections),
                       "JS": (HERE / "page.js").read_text() + (SRC / "diagrams.js").read_text(),
                       "MOD": edition}.items():
        page = page.replace(f"[[{key}]]", value)
    (OUT / f"{edition}.html").write_text(page)

    if beginner:
        return  # The alternate lesson links to the same code archive.

    with zipfile.ZipFile(OUT / f"{MOD}_code.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((SRC / "code").rglob("*")):
            rel = f.relative_to(SRC / "code")
            if f.is_file() and "__pycache__" not in rel.parts and f.suffix != ".db" and f.name != ".env" and ".pytest_cache" not in rel.parts:
                z.writestr(f"{MOD}_code/{rel.as_posix()}", MARK.sub("", f.read_text()))
    print(*(f"{p.name} {p.stat().st_size // 1024} KB" for p in sorted(OUT.iterdir())), sep="\n")


if __name__ == "__main__":  # site/build.py imports this file for its parser
    build(beginner="--beginner" in sys.argv[2:])
