const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const KEY = "resolvedesk-site-" + location.pathname.split("/").pop();
let saved = {};
try { saved = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch {} };

// contents: open beside the text on a wide screen, closed above it on a small one
const toc = $(".toc");
if (toc) {
  const wide = matchMedia("(min-width: 64rem)"), fit = () => { toc.open = wide.matches; };
  fit(); wide.addEventListener("change", fit);
  toc.addEventListener("click", e => { if (e.target.closest("a") && !wide.matches) toc.open = false; });
  const spy = new IntersectionObserver(items => items.forEach(i => {
    if (i.isIntersecting) $$("a", toc).forEach(a => a.toggleAttribute("aria-current", a.getAttribute("href") === "#" + i.target.id));
  }), { rootMargin: "-20% 0px -70% 0px" });
  $$("article > section, #lab").forEach(s => spy.observe(s));
}

// copy buttons
document.addEventListener("click", async e => {
  const b = e.target.closest(".copy"); if (!b) return;
  const code = $("code", b.closest(".code"));
  let ok = true;
  try { await navigator.clipboard.writeText(code.textContent); }
  catch { getSelection().selectAllChildren(code); ok = document.execCommand("copy"); }
  b.textContent = ok ? "Copied" : "Press Ctrl+C"; setTimeout(() => { b.textContent = "Copy"; }, 1600);
});

// checklists
$$("[data-save]").forEach(box => {
  box.checked = !!saved[box.dataset.save];
  box.addEventListener("change", () => { saved[box.dataset.save] = box.checked; save(); });
});

// one operating system for all commands of a page
const windows = /Win/.test(navigator.platform);
$$("[data-os]").forEach(f => { f.hidden = (f.dataset.os === "win") !== windows; });

// quiz
const questions = $$(".q");
function grade(q) {
  const chosen = $("input:checked", q), right = +q.dataset.right, why = $(".why", q);
  $$("label", q).forEach((l, i) => { l.classList.toggle("right", !!chosen && i === right); l.classList.toggle("wrong", !!chosen && i !== right && $("input", l).checked); });
  why.hidden = !chosen;
  if (chosen) $("strong", why).textContent = +chosen.value === right ? "Correct." : "Not quite.";
  const answered = questions.filter(x => $("input:checked", x)), good = answered.filter(x => $("input:checked", x).value === x.dataset.right);
  $(".score").textContent = answered.length ? `${good.length} right out of ${answered.length} answered` : "No answers yet";
}
questions.forEach((q, n) => {
  if (saved["q" + n] !== undefined) $$("input", q)[saved["q" + n]].checked = true;
  q.addEventListener("change", () => { saved["q" + n] = +$("input:checked", q).value; save(); grade(q); });
  grade(q);
});
$("#quiz-reset")?.addEventListener("click", () => questions.forEach((q, n) => { $$("input", q).forEach(i => { i.checked = false; }); delete saved["q" + n]; save(); grade(q); }));

// The animated maps. Their data comes from COURSE_MAP.html, where the format is explained.
{
/* MAPS */
const NS = "http://www.w3.org/2000/svg", still = matchMedia("(prefers-reduced-motion: reduce)").matches, PHASE = 850, REST = 700, LEAST = 5000;
const parse = f => { const [, back, e, n, bad] = f.match(/^(-?)(\w+?)(?:\*(\d+))?(!?)$/); return { back: !!back, e, n: +(n || 1), bad: !!bad }; };
const marker = (id, size) => `<marker id="${id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="${size}" markerHeight="${size}" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 5L0 10z"/></marker>`;
$$("[data-map]").forEach(fig => {
  const m = MAPS.find(x => x.id === fig.dataset.map), only = fig.dataset.step, id = m.id + "-";
  const steps = m.steps.map(s => ({ ...s, flow: s.flow.map(p => p.map(parse)) })), controls = $(`[data-steps="${m.id}"]`);
  fig.insertAdjacentHTML("afterbegin", `<div class="wide" tabindex="0" role="region" aria-label="Diagram: ${m.title}"><svg viewBox="0 0 960 ${m.h}" role="img" aria-label="${m.title}. ${m.text}"><defs>${marker(id + "a", 8)}${marker(id + "b", 11)}</defs>
${Object.entries(m.edges).map(([k, e]) => `<g class="edge" data-k="${k}"><path d="${e[0]}"/>${e[1] ? `<text x="${e[2]}" y="${e[3]}">${e[1]}</text>` : ""}</g>`).join("")}
${Object.entries(m.nodes).map(([k, [x, y, t, sub, w = 132]]) => `<g class="node" data-k="${k}"><rect x="${x - w / 2}" y="${y - 26}" width="${w}" height="52"/><text x="${x}" y="${y + (sub ? -2 : 5)}">${t}</text>${sub ? `<text class="sub" x="${x}" y="${y + 16}">${sub}</text>` : ""}</g>`).join("")}
<g class="dots"></g></svg></div>`);
  let cap = $("figcaption", fig);
  if (!cap) { cap = document.createElement("figcaption"); cap.innerHTML = "<span>Dots are requests. A red dot with a cross has failed.</span>"; fig.append(cap); }
  cap.insertAdjacentHTML("beforeend", ' <button type="button" class="link"></button>');
  const svg = $("svg", fig), dots = $(".dots", fig), button = $("button", cap), paths = {};
  let playing = !still, held = only !== undefined, step = 0, clock = 0, seen = false, last = 0;
  $$(".edge", fig).forEach(g => { paths[g.dataset.k] = g.firstElementChild; });
  const label = () => { button.textContent = playing ? "Pause the diagram" : "Play the diagram"; };
  function show(i) {
    const s = steps[i], used = new Set(s.flow.flat().map(f => f.e)); step = i; clock = 0; dots.replaceChildren();
    $$(".node", fig).forEach(g => {
      const v = m.nodes[g.dataset.k][5];
      g.classList.toggle("on", s.v ? v === s.v : s.on.includes(g.dataset.k)); g.classList.toggle("later", !!s.v && v > s.v);
    });
    $$(".edge", fig).forEach(g => {
      const vs = m.edges[g.dataset.k][4], on = used.has(g.dataset.k);
      g.classList.toggle("on", on); g.classList.toggle("off", !!s.v && !!vs && !vs.includes(s.v));
      paths[g.dataset.k].setAttribute("marker-end", `url(#${id}${on ? "b" : "a"})`);
      if (on) $(".node", fig).before(g); // active lines above the grey ones
    });
    if (controls) $$("[data-i]", controls).forEach((b, j) => { b.classList.toggle("now", j === i); if (b.type === "button") b.setAttribute("aria-pressed", j === i); });
  }
  function draw() {
    const flow = steps[step].flow, cycle = flow.length * PHASE + REST, t = clock % cycle, want = [];
    for (const f of flow[Math.floor(t / PHASE)] || []) {
      const p = paths[f.e], len = f.len ??= p.getTotalLength();
      for (let i = 0; i < f.n; i++) {
        let u = (t % PHASE) / PHASE * (1 + (f.n - 1) * .09) - i * .09; if (u < 0 || u > 1) continue;
        u = u * u * (3 - 2 * u); const stop = f.bad && u > .5, q = p.getPointAtLength((f.back ? 1 - (stop ? .5 : u) : stop ? .5 : u) * len);
        want.push([q.x, q.y, stop]);
      }
    }
    while (dots.childElementCount < want.length) {
      const g = document.createElementNS(NS, "g"); g.setAttribute("class", "dot");
      g.innerHTML = '<circle r="7"/><path d="M-3-3L3 3M3-3L-3 3"/>'; dots.append(g);
    }
    [...dots.children].forEach((g, i) => {
      const w = want[i]; g.style.display = w ? "" : "none"; if (!w) return;
      g.setAttribute("transform", `translate(${w[0]} ${w[1]})`); g.classList.toggle("fail", w[2]);
    });
    if (!held && clock >= cycle * Math.ceil(LEAST / cycle)) show((step + 1) % steps.length);
  }
  function frame(now) {
    const dt = Math.min(now - last, 60); last = now;
    if (!seen || !playing) return; // the observer or the button starts it again
    clock += dt; draw(); requestAnimationFrame(frame);
  }
  const go = () => { if (seen && playing) requestAnimationFrame(now => { last = now; frame(now); }); };
  new IntersectionObserver(([e]) => { const was = seen; seen = e.isIntersecting; if (!was) go(); }, { threshold: .05 }).observe(svg);
  button.addEventListener("click", () => { playing = !playing; if (playing && only === undefined) held = false; label(); go(); });
  for (const type of ["click", "pointerover", "focusin"]) controls?.addEventListener(type, e => {
    const b = e.target.closest("[data-i]"); if (!b || (type !== "click" && b.type === "button")) return;
    held = true; if (+b.dataset.i !== step || type === "click") show(+b.dataset.i);
  });
  controls?.addEventListener("pointerleave", () => { if (!$("button", controls)) held = false; });
  show(only !== undefined ? +only : still && m.id === "system" ? 2 : 0); label();
});
}
