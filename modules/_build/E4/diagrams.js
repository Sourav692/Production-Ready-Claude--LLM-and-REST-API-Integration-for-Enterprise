// --- diagram: slices
(() => {
  const lab = $("#slices-lab");
  // [simulate]
  const TRUE_SHARE = {
    v1: { English: 0.96, Hindi: 0.95, Hinglish: 0.92, Bengali: 0.67 },
    v2: { English: 0.96, Hindi: 0.95, Hinglish: 0.95, Bengali: 0.92 },
    v3: { English: 0.96, Hindi: 0.9, Hinglish: 0.75, Bengali: 0.5 } };
  function wilson(right, n, z = 1.96) {
    const p = right / n, middle = p + z * z / (2 * n), half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n));
    return [(middle - half) / (1 + z * z / n), (middle + half) / (1 + z * z / n)];
  }
  function simulate(version, bengali, gate) {
    const sizes = { English: 60, Hindi: 20, Hinglish: 20, Bengali: bengali };
    const rows = Object.entries(sizes).map(([name, n]) => ({ name, n, right: Math.round(TRUE_SHARE[version][name] * n) }));
    const all = { name: "All", n: rows.reduce((s, r) => s + r.n, 0), right: rows.reduce((s, r) => s + r.right, 0) };
    all.gate = all.right / all.n < 0.9 ? "blocks" : "ok";
    for (const r of rows) r.gate = gate === "average" ? "not checked" : r.n < 10 ? "too few tickets" : r.right / r.n < 0.8 ? "blocks" : "ok";
    const table = [all, ...rows];
    for (const r of table) [r.low, r.high] = wilson(r.right, r.n);
    const weak = Object.keys(sizes).filter(name => TRUE_SHARE[version][name] < 0.8);
    return { table, passed: table.every(r => r.gate !== "blocks"), weak };
  }
  // [/simulate]
  const pct = x => `${Math.round(x * 100)}%`;
  function draw() {
    const [version, bengali, gate] = $$("select", lab).map(s => s.value), said = $(".said", lab);
    const { table, passed, weak } = simulate(version, +bengali, gate), [all] = table, who = weak.join(" and ");
    said.classList.toggle("bad", passed && weak.length > 0);
    const reasons = table.filter(r => r.gate === "blocks").map(r => r.name === "All" ? "the average" : r.name).join(" and ");
    said.textContent = passed && !weak.length ? `Released, and that is right. The average is ${pct(all.right / all.n)}, and no language is weak.`
      : passed ? `Released with ${pct(all.right / all.n)}, and that is a mistake. Customers who write ${who} get many wrong answers. `
        + (gate === "average" ? "The average does not show it." : "The gate cannot see it, because 3 tickets are too few to decide.")
      : `Blocked because of ${reasons}. That is right, because this version is weak in ${who}.`
        + (gate === "average" ? " It was the average that stopped it, and it does not tell you where to look." : "");
    $(".rows", lab).innerHTML = `<li class="head"><span>Tickets</span><span>Right</span><span>Probably</span><span>Gate</span></li>` +
      table.map(r => `<li class="${r.gate === "blocks" ? "fail" : ""}"><span>${r.name}</span><span>${r.right} of ${r.n}, ${pct(r.right / r.n)}</span>`
        + `<span>${pct(r.low)} to ${pct(r.high)}</span><span><b>${r.gate}</b></span></li>`).join("");
  }
  lab.addEventListener("change", draw); draw();
})();
