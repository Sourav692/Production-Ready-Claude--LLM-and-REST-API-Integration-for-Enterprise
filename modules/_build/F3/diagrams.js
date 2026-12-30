
// --- diagram: limit
(() => {
  const lab = $("#limit-lab"), THINK = { low: 15, medium: 90, high: 110, xhigh: 250, max: 3000 }, ANSWER = 52;
  const check = $("[data-do=check]", lab);
  function draw() {
    const [effort, l] = $$("select", lab).map(s => s.value), limit = Number(l), need = THINK[effort] + ANSWER;
    const think = Math.min(THINK[effort], limit), text = Math.min(ANSWER, limit - think), cut = need > limit, on = check.getAttribute("aria-pressed") === "true";
    const span = Math.max(need, Math.min(limit, need * 1.25)), x = n => 10 + n / span * 340, w = n => Math.max(n / span * 340, n ? 2 : 0);
    const bar = (y, a, n, color) => `<rect x="${x(a)}" y="${y}" width="${w(n)}" height="26" style="fill:var(--color-${color})"/>`;
    const shown = limit <= span;
    $("svg", lab).innerHTML = `<text x="10" y="18">Claude would need ${need}</text>${bar(26, 0, THINK[effort], "rule-2")}${bar(26, THINK[effort], ANSWER, "good")}`
      + `<text x="10" y="76">You get ${think + text}</text>${bar(84, 0, think, "rule-2")}${bar(84, think, text, "good")}`
      + (shown ? `<line class="arrow now" x1="${x(limit)}" x2="${x(limit)}" y1="22" y2="116"/>` : "")
      + `<rect x="10" y="130" width="10" height="10" style="fill:var(--color-rule-2)"/><text x="25" y="139">Thinking ${think}</text><rect x="130" y="130" width="10" height="10" style="fill:var(--color-good)"/><text x="145" y="139">Answer ${text}</text>`
      + `<text x="350" y="139" text-anchor="end">Limit ${limit}</text>`;
    $("[data-v=stop]", lab).textContent = cut ? "max_tokens" : "end_turn";
    $("[data-v=paid]", lab).textContent = `${think + text} tokens, $${((think + text) / 1e5).toFixed(5)}`;
    const seen = $("[data-v=seen]", lab), bad = cut && !on;
    seen.textContent = !cut ? "The whole answer" : on ? "A clear error" : text ? "Half an answer that looks real" : "An empty box";
    seen.classList.toggle("bad", bad);
    const said = $(".said", lab); said.classList.toggle("bad", bad);
    said.textContent = !cut ? `Both parts fit. ${limit - need} tokens of the limit are left, and you do not pay for them.`
      : text ? `Thinking leaves room for ${text} of the ${ANSWER} answer tokens. ${on ? "Your code sees max_tokens and discards the text." : "Nobody notices."}`
      : `Thinking uses the whole limit. The answer never starts, and you still pay. ${on ? "Your code reports it." : "The screen stays blank."}`;
  }
  lab.addEventListener("change", draw);
  check.addEventListener("click", () => { check.setAttribute("aria-pressed", String(check.getAttribute("aria-pressed") !== "true")); draw(); });
  draw();
})();

// --- diagram: history
(() => {
  const lab = $("#history-lab"), Q = ["Order ord_0001 was charged twice.", "Which order did I ask about?", "Write to the customer.", "Make it shorter."];
  const GOOD = ["Claude says what to check first.", "You asked about order ord_0001.", "Claude writes a message about ord_0001.", "Claude shortens that message."];
  const SYSTEM = 15, QUESTION = 10, REPLY = 140;
  let turn = 0;
  function at(mode, t) {
    const from = mode === "new" ? t : mode === "trim" ? Math.max(0, t - 1) : 0;
    // The oldest answer that is still sent was made with something that is gone.
    const broken = (mode === "trim" && t >= 2) || (mode === "system" && t >= 2);
    return { from, broken, input: SYSTEM + QUESTION + (t - from) * (QUESTION + REPLY) };
  }
  function draw() {
    const mode = $("select", lab).value, now = at(mode, turn), rows = [];
    const fresh = mode === "system" && turn >= 2;
    rows.push([fresh ? "twice" : "read", "System prompt", fresh ? "changed" : SYSTEM]);
    for (let i = 0; i < turn; i++) {
      const sent = i >= now.from;
      rows.push([sent ? "read" : "", `Question ${i + 1}`, sent ? QUESTION : "not sent"], [sent ? "read" : "", `Answer ${i + 1}`, sent ? REPLY : "not sent"]);
    }
    rows.push(["read", `Question ${turn + 1}`, QUESTION]);
    $("[data-v=sent]", lab).innerHTML = rows.map(([c, a, b]) => `<li class="${c}"><span>${a}</span><span>${b}</span></li>`).join("");
    let total = 0;
    $("[data-v=tokens]", lab).innerHTML = Q.slice(0, turn + 1).map((_, i) => {
      const r = at(mode, i); if (!r.broken) total += r.input;
      return `<li class="${r.broken ? "missed" : "read"}"><span>Request ${i + 1}</span><span>${r.broken ? "400" : r.input}</span></li>`;
    }).join("") + `<li><span>All together</span><span>${total}</span></li>`;
    const lost = mode === "new" && turn > 0, said = $(".said", lab);
    const answer = now.broken ? `400. ${mode === "trim" ? "Question 1 is gone, but answer 2 was made with it." : "The old answers were made with the old system prompt."} The block is bound to a different conversation.`
      : lost ? ["", "I see no order number here.", "Which customer, and about what?", "Make what shorter?"][turn] : GOOD[turn];
    said.textContent = `Question ${turn + 1}: "${Q[turn]}" ${now.broken ? "The API answers" : "Result:"} ${answer}`;
    said.classList.toggle("bad", now.broken || lost);
    $("[data-do=next]", lab).disabled = turn === 3 || now.broken; $("[data-do=back]", lab).disabled = turn === 0;
  }
  lab.addEventListener("change", () => { turn = 0; draw(); });
  lab.addEventListener("click", e => {
    const what = e.target.closest("[data-do]")?.dataset.do; if (!what) return;
    turn = what === "reset" ? 0 : turn + (what === "next" ? 1 : -1); draw();
  });
  draw();
})();
