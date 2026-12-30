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
const MAPS = [
{ id: "system", h: 560, title: "The whole system",
  text: "Each version keeps what the last one could do. Dashed parts are not built yet.",
  cap: "Dots are requests. A dark dot with a cross is a request that failed.",
  nodes: {
    shop: [90, 70, "Shop", "sends a ticket", , 1], app: [285, 70, "App", "F4 to F6, I4, E3", , 1], queue: [480, 70, "Queue", "I4", , 2],
    worker: [675, 70, "Worker", "I1, I3, I4", , 2], redact: [870, 70, "Redaction", "E2", , 3], gate: [870, 185, "Gateway", "E1", , 3],
    claude: [870, 300, "Claude", "F3, I5", , 1], person: [90, 420, "A person", "E2", , 3], refund: [285, 420, "Refund tool", "I2, E2", , 2],
    orders: [480, 420, "Orders API", "F1, F2, E5", , 1], cases: [675, 420, "Four systems", "I7", , 2], legacy: [870, 420, "SOAP, bank file", "I8", , 2],
    trace: [130, 515, "Traces and tests", "I6", 212, 2], audit: [363, 515, "Audit log", "E3", 212, 3],
    evals: [597, 515, "Evals before release", "E4", 212, 3], drills: [830, 515, "Load tests and drills", "E6", 212, 3] },
  edges: {
    in: ["M156 60H216", "", 0, 0], out: ["M219 82H159", "", 0, 0], q: ["M351 70H411", "", 0, 0, [2, 3]], w: ["M546 70H606", "", 0, 0, [2, 3]],
    ac: ["M300 96V300H801", "ticket", 520, 292, [1]], ao: ["M270 96V360H480V391", "checks the order", 330, 352, [1]],
    r: ["M741 70H801", "", 0, 0, [3]], g: ["M870 96V156", "", 0, 0, [3]], c: ["M870 211V271", "", 0, 0, [3]],
    wc: ["M700 96V300H801", "", 0, 0, [2]], cw: ["M804 300H700V99", "asks for a tool", 708, 292, [2, 3]],
    t1: ["M650 96V360H285V391", "", 0, 0, [2, 3]], t2: ["M650 96V360H480V391", "", 0, 0, [2, 3]],
    t3: ["M650 96V360H675V391", "", 0, 0, [2, 3]], t4: ["M650 96V360H870V391", "tools", 760, 352, [2, 3]],
    pay: ["M351 420H411", "pays", 366, 412, [2, 3]], ask: ["M219 420H159", "large", 173, 412, [3]], back: ["M675 44V20H90V41", "answer", 370, 14, [2, 3]] },
  steps: [
    { v: 1, t: "Version 1", s: ["Modules F1 to F6, 34 hours", "A service that calls Claude, checks the JSON, streams replies and reads receipts."],
      flow: [["in"], ["ac"], ["-ac"], ["ao"], ["-ao"], ["out"]] },
    { v: 2, t: "Version 2", s: ["Modules I1 to I8, 46 hours", "Claude uses tools. Tickets survive a crash, and each refund is paid once."],
      flow: [["in*5"], ["q"], ["w"], ["wc"], ["cw"], ["t2", "t3", "t4"], ["-t2", "-t3", "-t4"], ["t1"], ["pay"], ["back"]] },
    { v: 3, t: "Version 3", s: ["Modules E1 to E6, 35 hours", "Several shops, a budget for each, limits on refunds, and evidence that it holds under load."],
      flow: [["in*3"], ["q*3"], ["w"], ["r"], ["g"], ["c"], ["cw"], ["t1", "t3", "t4"], ["pay", "ask"], ["back"]] }] },

{ id: "level-1", h: 500, title: "Level 1: one call you can trust",
  text: "F1 and F2 teach the web rules. Claude arrives in F3, and its answers become data, a service and a reader of receipts.",
  cap: "Project version 1. Choose a module to see its part.",
  nodes: {
    user: [90, 70, "Browser", "waits for a reply"], app: [285, 70, "FastAPI app", "F5"], call: [480, 70, "One call function", "F3"], claude: [870, 70, "Claude", ""],
    file: [90, 205, "Receipt", "photo or PDF"], check: [675, 205, "Schema and rules", "F4"], person: [870, 205, "A person", "F4"],
    look: [285, 340, "File checks", "F6"], read: [480, 340, "Claude reads it", "F6"], cmp: [675, 340, "Compare amounts", "F6"], cli: [870, 340, "Orders client", "F2"],
    login: [675, 450, "Login server", "F2"], orders: [870, 450, "Orders API", "F1"] },
  edges: {
    in: ["M156 60H216", "", 0, 0], out: ["M219 82H159", "", 0, 0], ac: ["M351 70H411", "", 0, 0], cc: ["M546 70H801", "tokens, effort, cost", 610, 62],
    rep: ["M850 96V138H675V176", "answer and stop_reason", 690, 131], fix: ["M609 193H480V99", "one repair", 510, 185], ok: ["M609 220H300V99", "valid labels", 400, 238],
    give: ["M741 205H801", "gives up", 746, 197], up: ["M156 205H240V99", "upload", 166, 197], lk: ["M270 96V311", "", 0, 0], rd: ["M351 340H411", "", 0, 0],
    cp: ["M546 340H606", "", 0, 0], co: ["M741 340H801", "", 0, 0], lo: ["M850 366V396H675V421", "one refresh", 715, 389], or: ["M885 366V421", "", 0, 0] },
  steps: [
    { t: "F1 HTTP and REST", s: ["Without it, a slow order system makes a program pay the same refund twice.", "You build a mock Orders API that fails on purpose."], on: ["cli", "orders"], flow: [["or!"], ["or"], ["-or"]] },
    { t: "F2 Authentication", s: ["Without it, 50 requests see an expired token and lock themselves out.", "You build a client that shares one token refresh."], on: ["cli", "login", "orders"], flow: [["co*6"], ["lo"], ["-lo"], ["or*6"]] },
    { t: "F3 First Claude call", s: ["Without it, an answer cut off after “Do not” looks complete.", "You build one function for all calls, with a log and a cost."], on: ["call", "claude"], flow: [["ac"], ["cc"], ["rep"]] },
    { t: "F4 Structured output", s: ["Without it, a burning charger gets low priority in valid JSON.", "You build ticket triage with one repair, then a person."], on: ["check", "call", "person"], flow: [["cc"], ["rep"], ["fix"], ["cc"], ["rep"], ["ok", "give"]] },
    { t: "F5 Service and streaming", s: ["Without it, a stream breaks mid-sentence and the page shows a green tick.", "You build the triage endpoint and a streaming reply."], on: ["user", "app"], flow: [["in"], ["ac"], ["cc"], ["rep"], ["ok"], ["out*7"]] },
    { t: "F6 Images and PDFs", s: ["Without it, edited receipts lead to 212 refunds that are too high.", "You build receipt reading, checked against your own records."], on: ["file", "look", "read", "cmp"], flow: [["up"], ["lk"], ["rd"], ["cp"], ["co"], ["or"], ["-or"]] }] },

{ id: "level-2", h: 500, title: "Level 2: actions that survive failure",
  text: "Claude now acts through your code. Every action stays safe under timeouts, load and crashes.",
  cap: "Project version 2. In I4, five copies of one webhook become one job.",
  nodes: {
    shop: [90, 75, "Shop", "sends webhooks"], sig: [285, 75, "Signature check", "I4"], queue: [480, 75, "Job queue", "I4"], worker: [675, 75, "Worker loop", "I1"], claude: [870, 75, "Claude", ""],
    lim: [675, 200, "Limits, retries", "I3"], cache: [870, 200, "Prompt cache", "I5"],
    refund: [285, 335, "Refund tool", "I2"], orders: [480, 335, "Orders API", ""], cases: [675, 335, "find_cases", "I7"], old: [870, 335, "Stock, payments", "I8"],
    trace: [285, 450, "One trace through four programs", "I6", 390], four: [675, 450, "Salesforce, ServiceNow, Jira, SAP", "I7", 236], bank: [870, 450, "SOAP, bank file", "I8", 132] },
  edges: {
    in: ["M156 75H216", "", 0, 0], q: ["M351 75H411", "", 0, 0], w: ["M546 75H606", "", 0, 0], c: ["M741 65H801", "", 0, 0], cr: ["M804 87H744", "", 0, 0],
    ca: ["M870 101V171", "same start", 878, 140], l: ["M675 101V171", "", 0, 0],
    t1: ["M675 226V270H285V306", "", 0, 0], t2: ["M675 226V270H480V306", "", 0, 0], t3: ["M675 226V306", "", 0, 0], t4: ["M675 226V270H870V306", "", 0, 0],
    pay: ["M351 335H411", "one key", 358, 327], f: ["M675 361V421", "", 0, 0], b: ["M870 361V421", "", 0, 0], back: ["M675 49V22H90V46", "answer by callback", 330, 16] },
  steps: [
    { t: "I1 Tool calling loop", s: ["Without it, an assistant repeats a failing lookup all night.", "You build an agent that answers questions about orders."], on: ["worker", "claude", "orders"], flow: [["c"], ["cr"], ["l"], ["t2"], ["-t2"], ["-l"], ["c"], ["cr"]] },
    { t: "I2 Idempotency", s: ["Without it, a timeout counts as “failed” and the refund is paid again.", "You build a refund tool that pays once for each order."], on: ["refund", "orders"], flow: [["t1"], ["pay"], ["-pay!"], ["pay"], ["-pay"]] },
    { t: "I3 Reliability", s: ["Without it, three layers of retries send twelve requests for one question.", "You build limits on time, calls and concurrency."], on: ["lim"], flow: [["l*6"], ["t2!"], ["t2"], ["-t2"]] },
    { t: "I4 Webhooks and jobs", s: ["Without it, a restart loses 40 accepted tickets.", "You build a webhook endpoint, a queue and a separate worker."], on: ["sig", "queue", "worker"], flow: [["in*5"], ["q*5"], ["w!"], ["w"], ["back"]] },
    { t: "I5 Prompt caching", s: ["Without it, a clock at the top of the prompt makes caching cost 25% more.", "You build a cached policy assistant with a token budget."], on: ["claude", "cache"], flow: [["c"], ["ca"], ["c*4"], ["-ca*4"], ["cr*4"]] },
    { t: "I6 Testing and tracing", s: ["Without it, Salesforce renames a field and all 600 tests stay green.", "You build contract tests and one trace for each ticket."], on: ["trace", "shop", "sig", "worker", "orders"], flow: [["in"], ["q"], ["w"], ["l"], ["t2"]] },
    { t: "I7 Enterprise systems", s: ["Without it, a misspelt filter shows a customer other people’s incidents.", "You build one tool that reads four systems."], on: ["cases", "four"], flow: [["t3"], ["f*4"], ["-f*4"], ["-t3"]] },
    { t: "I8 Legacy systems", s: ["Without it, 340 customers hear that they have not paid.", "You build tools for a SOAP warehouse and a bank file."], on: ["old", "bank"], flow: [["t4"], ["b"], ["-b!"], ["b"], ["-b"], ["-t4"]] }] },

{ id: "level-3", h: 595, title: "Level 3: safe for many shops",
  text: "One door for all models, hard limits on what can go wrong, and evidence for each decision.",
  cap: "Project version 3. In E1, the first model is down and the gateway tries the next one.",
  nodes: {
    a: [90, 55, "Shop A", "own login", 132], b: [90, 125, "Shop B", "own login", 132], app: [285, 90, "App", "E3"], worker: [480, 90, "Worker", ""], redact: [675, 90, "Redaction", "E2"], gate: [870, 90, "Gateway", "E1"],
    son: [560, 225, "Sonnet", "first choice"], opus: [715, 225, "Opus", "second"], oll: [870, 225, "Ollama", "local"],
    paid: [90, 225, "Paid once", "I2"], rules: [285, 225, "Refund rules", "E2"], person: [285, 335, "A person", "E2"], audit: [480, 335, "Audit log", "E3"],
    prompt: [675, 335, "New prompt", "E4"], evals: [870, 335, "Eval gate", "E4"], shadow: [870, 440, "Shadow run", "E4"], canary: [675, 440, "One shop", "E4"], live: [480, 440, "All shops", "E4"],
    old: [90, 440, "Old tickets", "E5"], batch: [285, 440, "Batch at night", "E5, half price"],
    sdk: [90, 545, "Agent SDK", "E5"], mcp: [285, 545, "MCP server", "E5"], orders: [480, 545, "Orders API", ""], drills: [772, 545, "Load tests and five failure drills", "E6", 328] },
  edges: {
    ia: ["M156 55H190V82H216", "", 0, 0], ib: ["M156 125H190V98H216", "", 0, 0], w: ["M351 90H411", "", 0, 0], r: ["M546 90H606", "", 0, 0], g: ["M741 90H801", "", 0, 0],
    m1: ["M870 116V160H560V196", "", 0, 0], m2: ["M870 116V160H715V196", "", 0, 0], m3: ["M870 116V196", "", 0, 0],
    rf: ["M455 116V225H354", "refund", 374, 217], sm: ["M219 225H159", "small", 172, 217], lg: ["M285 251V306", "large", 293, 283], ap: ["M219 335H90V254", "approved", 125, 327], au: ["M351 335H411", "", 0, 0],
    e1: ["M741 335H801", "", 0, 0], e2: ["M870 361V411", "passes", 878, 391], e3: ["M804 440H744", "", 0, 0], e4: ["M609 440H549", "", 0, 0],
    ba: ["M156 440H216", "", 0, 0], sd: ["M156 545H216", "", 0, 0], mo: ["M351 545H411", "", 0, 0] },
  steps: [
    { t: "E1 Gateway and fallback", s: ["Without it, a silent fallback doubles the bill.", "You build a gateway that every model call passes through."], on: ["gate", "son", "opus", "oll"], flow: [["g"], ["m1!"], ["m2"], ["-m2"]] },
    { t: "E2 Security", s: ["Without it, one friendly ticket gets 40 small refunds approved.", "You build refund rules, an approval step and redaction, then attack them."], on: ["redact", "rules", "person"], flow: [["r"], ["rf*3"], ["sm", "lg"], ["ap"]] },
    { t: "E3 Tenants and audit", s: ["Without it, a toy shop’s customer gets a pharmacy’s order.", "You build two shops on one app and test ten doors between them."], on: ["a", "b", "app", "audit"], flow: [["ia"], ["-ia"], ["ib"], ["-ib"], ["w"], ["au"]] },
    { t: "E4 Evals and release", s: ["Without it, a shorter prompt breaks Bengali tickets in every shop.", "You build a gate that blocks a worse prompt."], on: ["prompt", "evals", "shadow", "canary", "live"], flow: [["e1"], ["e2!"], ["e1"], ["e2"], ["e3"], ["e4"]] },
    { t: "E5 Batch, MCP, Agent SDK", s: ["Without it, an SDK agent reads a secret file.", "You build a nightly batch job and a shared server for the order tools."], on: ["old", "batch", "sdk", "mcp"], flow: [["ba*6"], ["sd"], ["mo"], ["-mo"], ["-sd"]] },
    { t: "E6 Load and design", s: ["Without it, “tested with 1,000 users” means a fake model that answers at once.", "You build a one-command start, five drills and a design document."], on: ["drills", "app", "worker", "gate"], flow: [["ia*6", "ib*6"], ["w*6"], ["r*6"], ["g*6"], ["m1!", "m2*3"], ["rf"]] }] }
];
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
