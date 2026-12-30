// --- diagram: gateway
(() => {
  const lab = $("#gateway-lab");
  // [simulate]
  const TICKETS = 18, FROM = 3, TO = 14, PAUSE = 5, THRESHOLD = 5, COOLDOWN = 30;
  // The same rules as Breaker in gateway.py. Without a breaker, every request passes.
  function makeBreaker(on) {
    let failures = 0, until = null;
    return {
      allow(now) {
        if (!on || until === null) return true;
        if (now < until) return false;
        until = now + COOLDOWN;
        return true;
      },
      record(ok, now) {
        if (ok) { failures = 0; until = null; }
        else if (++failures >= THRESHOLD) until = now + COOLDOWN;
      },
    };
  }
  // Gives one row for each ticket: {ticket, path: [[model, result]], answer, seconds}
  function simulate(trouble, both, breaker, local) {
    const breakers = { Sonnet: makeBreaker(breaker), Opus: makeBreaker(breaker) }, rows = [];
    let now = 0;
    for (let ticket = 1; ticket <= TICKETS; ticket++) {
      const start = now, path = [], bad = ticket >= FROM && ticket <= TO;
      let answer = null, stop = false;
      for (const model of ["Sonnet", "Opus"]) {
        if (!breakers[model].allow(now)) { path.push([model, "breaker open"]); continue; }
        if (!bad || (model === "Opus" && !both)) {
          now += 2; breakers[model].record(true, now); path.push([model, "answers"]); answer = model; break;
        }
        now += { hang: 40, 529: 0.5, 429: 0.5, spent: 0.1, 400: 0.1 }[trouble];
        breakers[model].record(trouble !== "529" && trouble !== "hang", now);
        path.push([model, { hang: "no answer", spent: "429, spend cap" }[trouble] ?? trouble]);
        if (trouble === "spent" || trouble === "400") { stop = true; break; }
      }
      if (!answer && !stop) {
        if (local) { now += 6; path.push(["Ollama", "answers"]); answer = "Ollama"; }
        else path.push(["Ollama", "not approved"]);
      }
      rows.push({ ticket, path, answer, stop, seconds: now - start });
      now += PAUSE;
    }
    return rows;
  }
  function sums(rows) {
    const hit = (model) => rows.filter(r => r.path.some(([m, what]) => m === model && !["answers", "breaker open"].includes(what))).length;
    return { answered: rows.filter(r => r.answer).length, waiting: rows.filter(r => !r.answer && !r.stop).length,
      person: rows.filter(r => r.stop).length, sick: hit("Sonnet"), slowest: Math.max(...rows.map(r => r.seconds)) };
  }
  // [/simulate]
  function draw() {
    const [trouble, both, breaker, local] = $$("select", lab).map(s => s.value), said = $(".said", lab);
    const rows = simulate(trouble, both === "yes", breaker === "yes", local === "yes"), sum = sums(rows);
    said.classList.toggle("bad", sum.answered < TICKETS);
    said.textContent = `${sum.answered} of ${TICKETS} tickets get an answer.`
      + (sum.waiting ? ` ${sum.waiting} wait in the queue until a model is back.` : "")
      + (sum.person ? ` ${sum.person} need a person. Another Claude model would say the same, so the gateway does not ask.` : "")
      + ` Sonnet fails ${sum.sick} requests. The slowest ticket takes ${sum.slowest} seconds.`;
    $(".rows", lab).innerHTML = `<li class="head"><span>Ticket</span><span>Who is asked</span><span>Seconds</span></li>` +
      rows.map(r => `<li class="${r.answer ? "" : "fail"}"><span>${r.ticket}</span><span>${r.path.map(([m, what]) => what === "answers" ? `<b>${m} answers</b>` : `${m}: ${what}`).join(", then ")}${r.answer ? "" : `. <b>${r.stop ? "Needs a person" : "Goes back to the queue"}</b>`}</span><span>${r.seconds.toFixed(1)}</span></li>`).join("");
  }
  lab.addEventListener("change", draw); draw();
})();
