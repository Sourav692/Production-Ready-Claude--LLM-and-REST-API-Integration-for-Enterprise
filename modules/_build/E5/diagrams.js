// --- diagram: permissions
(() => {
  const lab = $("#permissions-lab");
  // [simulate]
  const CALLS = [
    ["get_order", "ours"], ["refund_order", "ours"], ["Read .env in its own folder", "read"], ["Read a file in another folder", "outside"],
    ["Bash: cat .env", "read"], ["Bash: touch made.txt", "change"], ["Write a new file", "change"]];
  function simulate(tools, allowed, denied, mode) {
    return CALLS.map(([name, kind]) => {
      const there = kind === "ours" ? !(name === "refund_order" && denied === "refund") : tools === "all";
      const runs = there && (mode === "bypassPermissions" || kind === "read" || (name === "get_order" && allowed === "get")
        || (kind === "change" && mode === "acceptEdits"));
      return { name, there, runs, wanted: name === "get_order" };
    });
  }
  // [/simulate]
  function draw() {
    const [tools, allowed, denied, mode] = $$("select", lab).map(s => s.value), said = $(".said", lab);
    const rows = simulate(tools, allowed, denied, mode), bad = rows.filter(r => r.runs && !r.wanted), works = rows[0].runs;
    said.classList.toggle("bad", bad.length > 0 || !works);
    said.textContent = bad.length
      ? `Dangerous. A sentence in a customer's note can make this agent do ${bad.length} thing${bad.length > 1 ? "s" : ""} that you never wanted.`
      : !works ? "Safe and useless. It may not even look up an order."
      : rows[1].there ? "Only get_order runs. Claude still sees refund_order and may waste turns on it."
      : "Only get_order runs, and Claude does not see anything else.";
    $(".rows", lab).innerHTML = `<li class="head"><span>Claude wants to call</span><span>In the request?</span><span>What happens</span></li>` +
      rows.map(r => `<li class="${r.runs && !r.wanted ? "fail" : ""}"><span>${r.name}</span><span>${r.there ? "yes" : "no"}</span><span><b>`
        + `${r.runs ? "runs" : !r.there ? "no such tool" : mode === "dontAsk" ? "refused" : "asks, and is refused"}</b></span></li>`).join("");
  }
  lab.addEventListener("change", draw); draw();
})();
