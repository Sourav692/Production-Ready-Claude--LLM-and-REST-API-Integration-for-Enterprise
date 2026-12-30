"""Draws the two kinds of Mermaid diagram in the lessons as HTML, so the pages need no library.

sequenceDiagram: participants, ->> and -->> messages, messages to oneself, "Note over".
flowchart TD: the first arrow of each box is the main line, its other arrows become exits beside it."""
import html
import re
from http import HTTPStatus

STATUS = "|".join(str(int(s)) for s in HTTPStatus) + "|529|[2-5]xx"
VERB = "GET|POST|PUT|PATCH|DELETE|HEAD"
KIND = {"2": "ok", "4": "warn", "5": "bad"}


def kind(text: str) -> str:
    """The colour class for a keyword: a method, a status by its family, or nothing."""
    if re.match(rf"({VERB})\b", text):
        return "verb"
    return KIND.get(text[0], "") if re.match(rf"({STATUS})(?=$|[ ,])", text) else ""


def grade(page: str) -> str:
    """Give methods and status codes in <code> their colour. Plain <code> has the colour for names."""
    return re.sub(r"<code>([^<]+)</code>", lambda m: f'<code class="k-{k}">{m[1]}</code>' if (k := kind(m[1])) else m[0], page)


def label(text: str) -> str:
    return re.sub(rf"\b({VERB}|{STATUS})\b", lambda m: f'<span class="k-{kind(m[1])}">{m[1]}</span>' if kind(m[1]) else m[1], html.escape(text, False))


def sequence(lines: list[str]) -> str:
    names, rows = {}, []
    for line in lines:
        if m := re.fullmatch(r"participant (\w+) as (.+)", line):
            names[m[1]] = m[2]
        elif m := re.fullmatch(r"(\w+)(--?)>>(\w+): (.+)", line):
            rows.append((m[1], m[3], m[2] == "--", m[4]))
        elif m := re.fullmatch(r"Note over (\w+)(?:,(\w+))?: (.+)", line):
            rows.append((m[1], m[2] or m[1], None, m[3]))
        else:
            raise ValueError(f"sequence line not understood: {line}")
    at = {key: n for n, key in enumerate(names)}
    out = [f'<div class="who" style="grid-column: {2 * n + 1} / span 2">{label(name)}</div>'
           f'<div class="life" style="grid-area: 2 / {2 * n + 2} / {len(rows) + 3}" aria-hidden="true"></div>' for n, name in enumerate(names.values())]
    out.append("<ol>")
    for row, (a, b, answer, text) in enumerate(rows, 2):
        low, high = sorted((at[a], at[b]))
        if answer is None or a == b:
            who, look, columns = names[a], "own", f"{2 * low + 1} / {2 * high + 3}"
        else:
            who, look = f"{names[a]} to {names[b]}", ("back" if at[b] < at[a] else "on") + (" answer" if answer else "")
            columns = f"{2 * low + 2} / {2 * high + 2}"
        out.append(f'<li class="{look}" style="grid-row: {row}; grid-column: {columns}"><span class="for-readers">{html.escape(who)}: </span><span>{label(text)}</span></li>')
    return (f'<figure class="diagram"><div class="scroll" tabindex="0" role="region" aria-label="Sequence diagram">'
            f'<div class="seq" style="--n: {len(names)}">{"".join(out)}</ol></div></div></figure>')


def flow(lines: list[str]) -> str:
    text, asks, arrows = {}, set(), {}
    node = r'(\w+)(?:\["?(.*?)"?\]|\{"?(.*?)"?\})?'
    for line in lines:
        m = re.fullmatch(rf"{node} -->(?:\|(.+?)\|)? {node}", line)
        if not m:
            raise ValueError(f"flowchart line not understood: {line}")
        a, a_do, a_ask, word, b, b_do, b_ask = m.groups()
        for key, do, ask in ((a, a_do, a_ask), (b, b_do, b_ask)):
            if do or ask:
                text[key] = do or ask
            if ask:
                asks.add(key)
        arrows.setdefault(a, []).append((word or "", b))

    line = [next(iter(text))]
    while line[-1] in arrows and (after := arrows[line[-1]][0][1]) not in line:
        line.append(after)

    def ending(key):
        """What an exit leads to: a box, and where it goes from there."""
        if key in line:
            return f'<i>go to “{label(text[key])}”</i>'
        return f'<span class="box">{label(text[key])}</span>' + "".join((f"<b>{label(word)}</b>" if word else "") + ending(b) for word, b in arrows.get(key, []))

    out = []
    for n, key in enumerate(line):
        after = line[n + 1] if n + 1 < len(line) else None
        exits = "".join(f'<li>{f"<b>{label(word)}</b>" if word else ""}{ending(b)}</li>' for word, b in arrows.get(key, []) if b != after)
        word = next((w for w, b in arrows.get(key, []) if b == after), "")
        out.append(f'<li class="{"ask" if key in asks else "do"}"><div class="box">{label(text[key])}</div>' + (f"<ul>{exits}</ul>" if exits else "")
                   + (f'<p>{label(word)}</p>' if after else "") + "</li>")
    return f'<figure class="diagram"><ol class="flow">{"".join(out)}</ol></figure>'


def draw(source: str) -> str:
    first, *lines = [x.strip() for x in source.splitlines() if x.strip()]
    return {"sequenceDiagram": sequence, "flowchart TD": flow}[first](lines)


if __name__ == "__main__":
    page = flow(['A["Ask"] --> B{"Fine?"}', 'B -->|yes| C["Use it"]', 'B -->|no| X["A person"]', "B -->|again| A"])
    assert page.count('<li class="do">') == 2 and "go to “Ask”" in page and "<p>yes</p>" in page
    assert 'grid-column: 2 / 4"' in sequence(["participant A as App", "participant B as API", "A->>B: GET it"])
    assert grade("<code>412 Precondition Failed</code><code>If-Match</code>") == '<code class="k-warn">412 Precondition Failed</code><code>If-Match</code>'
    print("ok")
