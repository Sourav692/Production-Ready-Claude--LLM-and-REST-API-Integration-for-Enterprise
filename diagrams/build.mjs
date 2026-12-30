// Makes the animated SVGs for README.md from the diagrams in COURSE_MAP.html. GitHub runs no JavaScript in a
// README, but it plays animations inside an SVG image. Run it after a change: node diagrams/build.mjs
import { readFileSync, writeFileSync } from "node:fs";

const page = readFileSync(new URL("../COURSE_MAP.html", import.meta.url), "utf8");
const MAPS = new Function(`return ${page.match(/const MAPS = (\[[\s\S]*?\n\]);/)[1]}`)();
const PHASE = 850, REST = 700, LEAST = 5000, LAG = .09; // the same rhythm as in the page
const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const n5 = x => +Math.min(Math.max(x, 0), 1).toFixed(5);
const parse = f => { const [, back, e, n, bad] = f.match(/^(-?)(\w+?)(?:\*(\d+))?(!?)$/); return { back: !!back, e, n: +(n || 1), bad: !!bad }; };

const CSS = `text{font-family:"Hanken Grotesk",system-ui,-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;fill:#050d14}
.n rect{fill:#c5cbd1;stroke:#17212a;stroke-width:1.5}.n text{text-anchor:middle;font-size:14px;font-weight:600}.n .i{font-size:12.5px;font-weight:500;fill:#3b444c}
.on rect{fill:#8e005b;stroke:#8e005b}.on text,.on .i{fill:#f4f6f8}.later rect{fill:none;stroke:#737c85;stroke-dasharray:4 5}.later text{fill:#3b444c;font-weight:400}
.e path{fill:none;stroke:#737c85;stroke-width:1.5;marker-end:url(#a)}.e text{font-size:12.5px;fill:#3b444c}
.go path{stroke:#8e005b;stroke-width:2.5;marker-end:url(#b)}.go text{fill:#050d14;font-weight:600}
.d circle{fill:#8e005b;stroke:#e5eaee;stroke-width:2}.x circle{fill:#050d14}.x path{stroke:#e5eaee;stroke-width:2.2}
.t{font-size:19px;font-weight:600}.s{font-size:15px}@media(prefers-reduced-motion:reduce){.d{display:none}}`;

for (const m of MAPS) {
  const steps = m.steps.map(s => { const flow = s.flow.map(p => p.map(parse)), cycle = flow.length * PHASE + REST; return { ...s, flow, cycle, times: Math.ceil(LEAST / cycle) }; });
  const total = steps.reduce((t, s) => t + s.cycle * s.times, 0), dur = `dur="${total / 1000}s" repeatCount="indefinite"`;
  const shown = (a, b) => `<animate attributeName="visibility" calcMode="discrete" ${dur} values="${a > 0 ? "hidden;" : ""}visible${b < total ? ";hidden" : ""}" keyTimes="0${a > 0 ? ";" + n5(a / total) : ""}${b < total ? ";" + n5(b / total) : ""}"/>`;
  const dot = (path, a, b, from, to, bad) => {
    const [x, y] = [n5(a / total), n5(b / total)];
    return `<g class="d${bad ? " x" : ""}" visibility="hidden"><circle r="7"/>${bad ? '<path d="M-3-3L3 3M3-3L-3 3"/>' : ""}${shown(Math.max(a, 1), b)}`
      + `<animateMotion path="${path}" ${dur} calcMode="spline" keyPoints="${from};${from};${to};${to}" keyTimes="0;${x};${y};1" keySplines="0 0 1 1;.42 0 .58 1;0 0 1 1"/></g>`;
  };
  let start = 0;
  const scenes = steps.map((s, i) => {
    const used = new Set(s.flow.flat().map(f => f.e)), end = start + s.cycle * s.times;
    const edges = Object.entries(m.edges).filter(([, e]) => !s.v || !e[4] || e[4].includes(s.v)).sort(([a], [b]) => used.has(a) - used.has(b))
      .map(([k, e]) => `<g class="e${used.has(k) ? " go" : ""}"><path d="${e[0]}"/>${e[1] ? `<text x="${e[2]}" y="${e[3]}">${esc(e[1])}</text>` : ""}</g>`);
    const nodes = Object.entries(m.nodes).map(([k, [x, y, t, id, w = 132, v]]) => {
      const c = (s.v ? v === s.v : s.on.includes(k)) ? " on" : s.v && v > s.v ? " later" : "";
      return `<g class="n${c}"><rect x="${x - w / 2}" y="${y - 26}" width="${w}" height="52" rx="3"/><text x="${x}" y="${y + (id ? -2 : 5)}">${esc(t)}</text>${id ? `<text class="i" x="${x}" y="${y + 16}">${esc(id)}</text>` : ""}</g>`;
    });
    const dots = [];
    for (let r = 0; r < s.times; r++) s.flow.forEach((phase, k) => phase.forEach(f => {
      const t0 = start + r * s.cycle + k * PHASE, len = PHASE / (1 + (f.n - 1) * LAG), path = m.edges[f.e][0], from = f.back ? 1 : 0;
      for (let j = 0; j < f.n; j++) {
        const a = t0 + j * LAG * len;
        if (!f.bad) dots.push(dot(path, a, a + len, from, 1 - from));
        else dots.push(dot(path, a, a + len / 2, from, .5), dot(path, a + len / 2, t0 + PHASE, .5, .5, true));
      }
    }));
    const text = `<text class="t" x="24" y="${m.h + 24}">${esc(s.t)}</text>${s.s.map((x, j) => `<text class="s" x="24" y="${m.h + 48 + j * 22}">${esc(x)}</text>`).join("")}`;
    const scene = `<g visibility="${i ? "hidden" : "visible"}">${shown(start, end)}${edges.join("")}${nodes.join("")}${text}</g>${dots.join("")}`;
    start = end; return scene;
  });
  const marker = (id, size, fill) => `<marker id="${id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="${size}" markerHeight="${size}" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 5L0 10z" fill="${fill}"/></marker>`;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 ${m.h + 88}" role="img" aria-label="${esc(m.title)}"><style>${CSS}</style><defs>${marker("a", 8, "#737c85")}${marker("b", 11, "#8e005b")}</defs>
<rect width="960" height="${m.h + 88}" fill="#e5eaee"/>\n${scenes.join("\n")}\n</svg>\n`;
  writeFileSync(new URL(`${m.id}.svg`, import.meta.url), svg);
  console.log(`${m.id}.svg ${(svg.length / 1024).toFixed(0)} KB, one round ${(total / 1000).toFixed(0)} s`);
}
