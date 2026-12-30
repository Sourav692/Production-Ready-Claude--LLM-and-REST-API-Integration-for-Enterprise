const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const KEY = "resolvedesk-" + document.body.dataset.module;
let saved = {};
try { saved = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch {} };

// saved checkboxes and section progress
const marks = $$("[data-section]");
function progress() {
  const done = marks.filter(m => m.checked);
  $("#count").textContent = done.length; $("#total").textContent = marks.length;
  marks.forEach(m => $(`nav a[href="#${m.dataset.section}"]`).classList.toggle("done", m.checked));
  const next = marks.find(m => !m.checked), go = $("#resume");
  go.href = "#" + (next || marks[0]).dataset.section;
  go.textContent = !done.length ? "Start the module" : next ? "Continue where you stopped" : "Read it again";
}
$$("[data-save]").forEach(box => {
  box.checked = !!saved[box.dataset.save];
  box.addEventListener("change", () => { saved[box.dataset.save] = box.checked; save(); progress(); });
});
progress();
// two clicks instead of a confirm() box
$("#reset").addEventListener("click", e => {
  const b = e.currentTarget;
  if (b.dataset.sure) { saved = {}; save(); location.reload(); return; }
  b.dataset.sure = 1; b.textContent = "Click again to clear";
  setTimeout(() => { delete b.dataset.sure; b.textContent = "Clear my progress"; }, 4000);
});

// theme
const root = document.documentElement, themeButton = $("#theme");
const isDark = () => root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
const nameTheme = () => { themeButton.textContent = isDark() ? "Light mode" : "Dark mode"; };
themeButton.addEventListener("click", () => {
  root.dataset.theme = isDark() ? "light" : "dark"; nameTheme();
  try { localStorage.setItem("resolvedesk-theme", root.dataset.theme); } catch {}
});
nameTheme();

// contents menu
const nav = $("#contents"), menu = $("#menu");
const openMenu = on => { nav.classList.toggle("open", on); menu.setAttribute("aria-expanded", on); menu.textContent = on ? "Close" : "Contents"; };
menu.addEventListener("click", () => openMenu(!nav.classList.contains("open")));
nav.addEventListener("click", e => { if (e.target.closest("a")) openMenu(false); });
addEventListener("keydown", e => { if (e.key === "Escape" && nav.classList.contains("open")) { openMenu(false); menu.focus(); } });
const spy = new IntersectionObserver(items => items.forEach(i => {
  if (!i.isIntersecting) return;
  $$("nav a").forEach(a => a.getAttribute("href") === "#" + i.target.id ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
}), { rootMargin: "-20% 0px -70% 0px" });
$$("main section").forEach(s => spy.observe(s));

// copy buttons
document.addEventListener("click", async e => {
  const b = e.target.closest(".copy"); if (!b) return;
  const code = $("code", b.closest(".code")), text = code.textContent;
  let ok = true;
  try { await navigator.clipboard.writeText(text); }
  catch { // clipboard API is blocked: select the text and use the old command
    getSelection().selectAllChildren(code); ok = document.execCommand("copy");
  }
  b.textContent = ok ? "Copied" : "Press Ctrl+C"; setTimeout(() => { b.textContent = "Copy"; }, 1600);
});

// one operating system choice for the whole page
$$(".os").forEach(box => {
  const row = document.createElement("div"); row.className = "oswitch";
  row.innerHTML = '<button type="button" class="btn" data-pick="mac">macOS or Linux</button><button type="button" class="btn" data-pick="win">Windows</button>';
  box.prepend(row);
});
function pickOs(os) {
  $$("[data-os]").forEach(f => { f.hidden = f.dataset.os !== os; });
  $$("[data-pick]").forEach(b => b.setAttribute("aria-pressed", b.dataset.pick === os));
}
pickOs(saved.os || (/Win/.test(navigator.platform) ? "win" : "mac"));
document.addEventListener("click", e => {
  const b = e.target.closest("[data-pick]"); if (!b) return;
  const before = b.getBoundingClientRect().top;
  pickOs(saved.os = b.dataset.pick); save();
  scrollBy(0, b.getBoundingClientRect().top - before); // keep the button under the pointer
});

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
});
questions.forEach(grade);
$("#quiz-reset").addEventListener("click", () => questions.forEach((q, n) => { $$("input", q).forEach(i => { i.checked = false; }); delete saved["q" + n]; save(); grade(q); }));
