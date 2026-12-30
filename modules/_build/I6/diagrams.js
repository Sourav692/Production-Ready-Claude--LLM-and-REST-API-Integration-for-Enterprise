// --- diagram: trace
(() => {
  const lab = $("#trace-lab");
  // [simulate]
  // Gives the spans that reach the file: {id, parent, trace, name, who, start, end, failed, note}
  function simulate(story, job, orders, attempts) {
    const spans = [], lost = new Set();
    let ids = 0, traces = 1;
    function add(parent, name, who, start, end, { failed = false, note = "", trace = parent.trace } = {}) {
      const s = { id: ++ids, parent: parent.id, trace, name, who, start, end, failed, note };
      spans.push(s);
      return s;
    }
    function ask(parent, prompt, start, failures) {
      const pauses = [0, 0.5, 1.4], end = failures ? start + 1.5 + 1 : start + 1;
      const call = add(parent, `ask ${prompt}`, "worker", start, end);
      const sdk = add(call, "anthropic.messages.create", "worker", start, end, { note: failures ? "resend_count=2" : "" });
      if (attempts) for (let n = 0; n <= failures; n++) {
        const last = n === failures, begin = start + pauses[n];
        add(sdk, "POST /v1/messages", "worker", begin, last ? end : begin + 0.05, { failed: !last, note: last ? "200" : "529" });
      }
      return end;
    }
    function work(root, start, attempt) {
      const process = add(root, "process ticket", "worker", start, 0, { note: `attempt=${attempt}`, trace: job ? root.trace : ++traces });
      let now = ask(process, "triage", start, story === "busy" ? 2 : 0);
      if (story === "dead" && attempt === 1) { lost.add(process.id); return now; }  // killed: this span never ended
      const agent = add(process, "invoke_agent refunds", "worker", now, 0);
      now = ask(agent, "refunds", now, 0);
      const length = story === "slow" ? 6 : 0.1;
      const tool = add(agent, "execute_tool get_order", "worker", now, now + length);
      const client = add(tool, "GET /orders/{order_id}", "worker", now, now + length, { note: "200" });
      add(orders ? client : { id: null }, "GET /v1/orders/{order_id}", "orders-api", now + 0.01, now + length - 0.01,
        { note: "200", trace: orders ? client.trace : ++traces });
      now = ask(agent, "refunds", now + length, 0);
      agent.end = process.end = now;
      return now;
    }
    const web = add({ id: null, trace: 1 }, "POST /v1/webhooks/tickets", "resolvedesk-api", 0, 0.02, { note: "202" });
    const end = work(web, 0.3, 1);
    if (story === "dead") work(web, end + 18, 2);
    if (!job) spans.forEach(s => { if (s.name === "process ticket") s.parent = null; });
    return spans.filter(s => !lost.has(s.id));
  }
  // The lines of one trace: [span, depth, parent missing?]
  function tree(spans) {
    const known = new Set(spans.map(s => s.id)), lines = [];
    const show = (s, depth) => { lines.push([s, depth, s.parent !== null && !known.has(s.parent)]); spans.filter(c => c.parent === s.id).forEach(c => show(c, depth + 1)); };
    spans.filter(s => !known.has(s.parent)).forEach(s => show(s, 0));
    return lines;
  }
  // [/simulate]
  const STORY = {
    normal: "The ticket took 3.4 seconds, and Claude needed 3 of them.",
    busy: "Claude refused twice with 529. The SDK repeated the request, and the third attempt worked.",
    slow: "The call to the Orders API needed 6 seconds.",
    dead: "The worker was killed after the triage. Its span \"process ticket\" never ended, and nobody has written it. Another worker began again when the lease was over.",
  };
  function draw() {
    const [story, ...yes] = $$("select", lab).map(s => s.value), [job, orders, attempts] = yes.map(v => v === "yes");
    const spans = simulate(story, job, orders, attempts), said = $(".said", lab);
    const traces = [...new Set(spans.map(s => s.trace))].map(t => spans.filter(s => s.trace === t)), whole = Math.max(...spans.map(s => s.end));
    const gaps = [];
    if (!job) gaps.push("The trace of the webhook ends with 202. You cannot get from there to the work.");
    if (!orders) gaps.push(story === "slow" ? "You cannot tell whether the Orders API or the network was the reason." : "The work in the Orders API is in a trace of its own.");
    if (!attempts && story === "busy") gaps.push("You see one long call with resend_count=2. The 529 answers and the pauses are invisible.");
    said.classList.toggle("bad", gaps.length > 0);
    const found = story === "slow" && orders ? ["Its own span shows that the time was lost inside and not on the way."] : [];
    said.textContent = [STORY[story], ...found, ...gaps, traces.length === 1 ? "One trace shows all of it." : `There are ${traces.length} traces.`].join(" ");
    $("[data-v=traces]", lab).innerHTML = traces.map((list, n) => `<h4>Trace ${n + 1}</h4><ul class="rows">` + tree(list).map(([s, depth, orphan]) =>
      `<li class="${s.failed ? "fail" : ""}"><span class="name" style="padding-left:${depth * 0.6}rem">${orphan ? "(parent missing) " : ""}${s.failed ? "<b>failed</b> " : ""}${s.name} <small>${s.who}, ${(s.end - s.start).toFixed(2)} s${s.note ? ", " + s.note : ""}</small></span>` +
      `<span class="track" aria-hidden="true"><i style="left:${s.start / whole * 99}%;width:${(s.end - s.start) / whole * 99}%"></i></span></li>`).join("") + "</ul>").join("");
  }
  lab.addEventListener("change", draw); draw();
})();
