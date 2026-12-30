// --- diagram: pages
(() => {
  const lab = $("#pages-lab");
  // [simulate]
  // The table in its fixed order: [title, whose, hidden by an access rule?]
  const TABLE = [
    ["Confidential 1", "Asha", true], ["Confidential 2", "Asha", true], ["Confidential 3", "Asha", true], ["Confidential 4", "Asha", true],
    ["VPN down", "Asha", false], ["Laptop stolen, police report", "Omar", false], ["Password expired", "Asha", false], ["Confidential 5", "Asha", true],
    ["No sound", "Asha", false], ["Phone is locked", "Sean", false], ["Printer is jammed", "Asha", false], ["Screen stays dark", "Asha", false],
  ].map(([title, who, hidden]) => ({ title, who, hidden }));
  // Gives {pages: [{offset, rows}], total, shown, foreign, missed, stopped}. A row has a state: hidden, shown, foreign or unread.
  function simulate(filter, stop, check, size) {
    const match = TABLE.filter(r => !filter || r.who === "Asha"), pages = [];
    let stopped = false, offset = 0, more = true;
    while (more && !stopped) {
      const cut = match.slice(offset, offset + size), rows = [];
      for (const [n, r] of cut.entries()) {
        const foreign = r.who !== "Asha";
        const state = r.hidden ? "hidden" : stopped ? "unread" : foreign && check ? "wrong" : foreign ? "foreign" : "shown";
        if (state === "wrong") stopped = true;
        rows.push({ ...r, position: offset + n + 1, state });
      }
      const received = cut.filter(r => !r.hidden).length;
      pages.push({ offset, rows, received });
      offset += size;
      more = stop === "total" ? offset < match.length : stop === "empty" ? received > 0 : received === size;
    }
    const all = pages.flatMap(p => p.rows), visible = match.filter(r => r.who === "Asha" && !r.hidden).length;
    const shown = stopped ? 0 : all.filter(r => r.state === "shown").length, foreign = stopped ? 0 : all.filter(r => r.state === "foreign").length;
    return { pages, total: match.length, shown, foreign, missed: stopped ? 0 : visible - shown, stopped };
  }
  // [/simulate]
  const STATE = {
    hidden: "removed by an access rule", shown: "goes to Claude", foreign: "<b>belongs to somebody else</b>, goes to Claude",
    wrong: "<b>belongs to somebody else</b>, stop", unread: "not read",
  };
  function draw() {
    const [filter, stop, check, size] = $$("select", lab).map(s => s.value), said = $(".said", lab);
    const run = simulate(filter === "yes", stop, check === "yes", Number(size)), words = [];
    if (run.stopped) words.push("The adapter stops with an error. Claude gets no rows and says that it could not check ServiceNow. A developer sees the problem in the log.");
    else {
      words.push(run.shown + run.foreign === 0 ? "Claude says: nothing is open." : `Claude gets ${run.shown + run.foreign} incidents.`);
      if (run.foreign) words.push(`${run.foreign === 1 ? "One of them belongs" : run.foreign + " of them belong"} to other people. ServiceNow ignored the condition and sent no error.`);
      if (run.missed) words.push(`${run.missed} of Asha's five visible incidents are missing, and nobody notices.`);
      if (!run.foreign && !run.missed) words.push("They are complete and correct.");
      else if (filter === "no" && !run.foreign) words.push("The typing error is still there. The program stopped before it could be seen.");
    }
    said.classList.toggle("bad", !run.stopped && (run.foreign > 0 || run.missed > 0));
    said.textContent = words.join(" ");
    $("[data-v=pages]", lab).innerHTML = run.pages.map((p, n) => `<h4>Request ${n + 1}: offset ${p.offset}, limit ${size}. ${p.received} rows arrive, X-Total-Count is ${run.total}</h4>` +
      (p.rows.length ? `<ul class="rows">` + p.rows.map(r => `<li class="${r.state === "hidden" || r.state === "unread" ? "off" : r.state === "shown" ? "" : "fail"}"><span>${r.position}</span><span>${r.title}</span><span>${STATE[r.state]}</span></li>`).join("") + "</ul>" : "<p>Nothing is left.</p>")).join("");
  }
  lab.addEventListener("change", draw); draw();
})();
