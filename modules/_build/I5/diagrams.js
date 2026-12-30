// --- diagram: cache
(() => {
  const lab = $("#cache-lab");
  // [simulate]
  const SIZES = { tools: 800, system: 2200, history: 500, question: 100 }, MINIMUM = 512;
  // The parts of a request in the order of the cache. A part is [name, content, tokens].
  function parts(change, second) {
    const other = kind => second && change === kind ? "changed" : "same";
    const model = other("model"), settings = other("effort");
    const list = [["Tools", `${model} ${other("tool")}`, SIZES.tools], ["System prompt", other("clock"), SIZES.system],
      ["Earlier messages", settings, SIZES.history], ["Question", settings + " one", SIZES.question]];
    if (second && change === "turn") list.push(["Answer and new question", "two", 200]);
    else if (second && change === "question") list[3][1] = settings + " two";
    return list;
  }
  const prefix = (list, n) => list.slice(0, n + 1).map(p => p[1]).join("|");
  const size = (list, n) => list.slice(0, n + 1).reduce((sum, p) => sum + p[2], 0);
  function send(list, mark, cache) {
    const marks = { none: [], system: [1], last: [list.length - 1], both: [1, list.length - 1] }[mark].filter(n => size(list, n) >= MINIMUM);
    let read = -1;
    for (const m of marks) for (let n = m; n >= 0; n--) if (n > read && cache.has(prefix(list, n))) read = n;
    const end = marks.length ? Math.max(...marks) : -1;
    const rows = list.map((p, n) => [p[0], p[2], n <= read ? "read" : n <= end ? "written" : "full price"]);
    const paid = rows.reduce((sum, [, t, how]) => sum + t * { read: 0.05, written: 1.25, "full price": 1 }[how], 0);
    return { rows, paid, all: size(list, list.length - 1), writes: marks.map(m => prefix(list, m)) };
  }
  function simulate(change, mark) {
    const cache = new Set(), first = send(parts(change, false), mark, cache);
    if (change !== "late" && change !== "together") first.writes.forEach(w => cache.add(w));
    return { first, second: send(parts(change, true), mark, cache) };
  }
  // [/simulate]
  const dollars = tokens => "$" + (tokens * 2 / 1e6).toFixed(5);
  const WHY = {
    question: { system: "The system prompt is read. Only the question costs the full price.",
      last: "The only entry ends with the old question. The new request contains no such text, and nothing is read.",
      both: "The system prompt is read. The messages are written again and nobody will read them." },
    turn: { system: "The system prompt is read. The conversation costs the full price in every turn.",
      last: "The new request starts with the whole old one. The API finds the entry behind the new mark.",
      both: "Everything old is read, and only the new part is written." },
    clock: "The first line has changed, and so everything after it is new. The tools stand before it, but no mark ends there.",
    tool: "The tools come first. One more tool, and the rest of the prompt is new too.",
    model: "Every model has a cache of its own.",
    effort: { system: "The effort reaches the messages. In this example, the system prompt stands before it and is read.",
      last: "The effort changes the messages, and the only mark is there.",
      both: "The system prompt is read. The messages are written again." },
    late: "The entry ended 5 minutes after its last use.",
    together: "The entry can be read when the first answer has begun. The second request was too early, and both write.",
  };
  function draw() {
    const [change, mark] = $$("select", lab).map(s => s.value), { first, second } = simulate(change, mark), said = $(".said", lab);
    [["first", first], ["second", second]].forEach(([name, r]) => {
      const rows = r.rows.map(([a, t, how]) => [`${a}, ${t.toLocaleString("en-US")} tokens`, how, how === "read" ? "read" : how === "written" ? "missed" : ""]);
      rows.push(["<b>Input cost</b>", `<b>${dollars(r.paid)}</b>`, ""], ["Without a cache", dollars(r.all), ""]);
      $(`[data-v=${name}]`, lab).innerHTML = rows.map(([a, b, c]) => `<li class="${c}"><span>${a}</span><span>${b}</span></li>`).join("");
    });
    const both = first.paid + second.paid, plain = first.all + second.all, percent = Math.round((both / plain - 1) * 100);
    const why = mark === "none" ? "Without a mark, nothing is written and nothing is read." : WHY[change][mark] || WHY[change];
    said.classList.toggle("bad", percent > 0);
    said.textContent = `${why} Both requests together: ${percent > 0 ? percent + "% more" : percent < 0 ? -percent + "% less" : "the same price"}${percent ? " than without a cache" : ""}.`;
  }
  lab.addEventListener("change", draw); draw();
})();
