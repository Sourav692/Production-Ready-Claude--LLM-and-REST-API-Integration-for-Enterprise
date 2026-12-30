
// --- diagram: retry
(() => {
  const lab = $("#retry-lab"), X = { c: 50, s: 180, d: 310 };
  let step = 0, plan;
  function build() {
    const v = Object.fromEntries($$("select", lab).map(s => [s.dataset.k, s.value]));
    const get = v.action === "get", keyed = v.action === "key", name = get ? "GET order" : "POST refund";
    const frames = []; let total = 0, stored = false, belief = "Nothing sent yet";
    const add = (from, to, label, text, lost) => frames.push({ from, to, label, text, lost, total, belief });
    add(null, null, "", "Press Next step to send the first request.");
    const attempt = (n, fail) => {
      belief = "Waiting for an answer";
      if (fail === "request") {
        add("c", "s", name, "The client sends the request. It is lost on the way, and the API never sees it.", true);
        belief = "Unknown: no answer arrived"; add(null, null, "", "The client's timeout ends. It cannot tell where the message was lost."); return;
      }
      add("c", "s", name, n === 1 ? "The client sends the request. It reaches the API." : "The client sends the same request again. It reaches the API.");
      if (fail === "503") { belief = "Temporary failure (503)"; add("s", "c", "503", "The API refuses before doing any work. The client sees a 503, which does not say whether work was done."); return; }
      if (get) add("s", "d", "read", "The API reads the order. Nothing changes.");
      else if (keyed && stored) add("s", "d", "find key", "The API finds the key. This action is already done, and it loads the saved result.");
      else { total += 500; stored = true; add("s", "d", "save refund", `The API saves a refund of ₹500${keyed ? " together with its key" : ""}.`); }
      if (fail === "reply") { add("s", "c", get ? "200" : "201", "The API answers. The reply is lost on the way back.", true); belief = "Unknown: no answer arrived"; add(null, null, "", "The client's timeout ends. This looks exactly like a lost request."); return; }
      belief = get ? "Order read" : "Refund of ₹500 done"; add("s", "c", get ? "200" : "201", "The reply arrives.");
    };
    attempt(1, v.fail);
    const again = v.rule === "always" || (v.rule === "safe" && v.action !== "post");
    if (again) attempt(2, "none");
    else add(null, null, "", v.rule === "never" ? "The client gives up." : "A POST without a key is not safe to repeat. The client stops, and someone must check the state.");
    const paidTwice = total > 500, unsure = !again;
    const result = paidTwice ? "Paid twice. The client thinks it paid once." : !unsure ? (get ? "Correct. Reading twice does no harm." : (v.action === "post" ? "One refund this time. The same rule pays twice when the reply is lost." : "Correct. One refund, and the client knows it."))
      : get ? "No data, no harm." : total ? "One refund exists, and the client does not know." : "No refund, and the client is not sure.";
    return { frames, result, bad: paidTwice || (unsure && !get) };
  }
  function draw() {
    const { frames, result, bad } = plan, f = frames[step], end = step === frames.length - 1, rows = frames.slice(0, step + 1).filter(x => x.from);
    const total = frames.filter(x => x.from).length, H = 48 + total * 34;
    let svg = Object.entries({ c: "Client", s: "Orders API", d: "Database" }).map(([k, t]) => `<text x="${X[k]}" y="20" text-anchor="middle">${t}</text><line class="lane" x1="${X[k]}" x2="${X[k]}" y1="28" y2="${H - 6}"/>`).join("");
    rows.forEach((r, i) => {
      const y = 58 + i * 34, dir = Math.sign(X[r.to] - X[r.from]), now = r === f ? " now" : "";
      const a = X[r.from] + dir * 4, b = r.lost ? (X[r.from] + X[r.to]) / 2 + dir * 20 : X[r.to] - dir * 4;
      svg += `<text x="${(X[r.from] + X[r.to]) / 2}" y="${y - 6}" text-anchor="middle">${r.label}</text><line class="arrow${now}${r.lost ? " lost" : ""}" x1="${a}" x2="${b}" y1="${y}" y2="${y}"/>`;
      svg += r.lost ? `<path class="arrow${now}" d="M${b - 5} ${y - 5}l10 10m0 -10l-10 10"/>` : `<path class="tip${now}" d="M${b} ${y}l${-dir * 8} -5v10z"/>`;
    });
    const el = $("svg", lab); el.setAttribute("viewBox", `0 0 360 ${H}`); el.innerHTML = svg;
    $(".said", lab).textContent = `Step ${step} of ${frames.length - 1}. ${f.text}`;
    $("[data-v=belief]", lab).textContent = f.belief; $("[data-v=truth]", lab).textContent = "₹" + f.total.toLocaleString("en-IN");
    const r = $("[data-v=result]", lab); r.textContent = end ? result : "Keep stepping to see"; r.classList.toggle("bad", end && bad);
    $("[data-do=next]", lab).disabled = end; $("[data-do=back]", lab).disabled = step === 0;
  }
  const restart = () => { step = 0; plan = build(); draw(); };
  lab.addEventListener("change", restart);
  lab.addEventListener("click", e => {
    const what = e.target.closest("[data-do]")?.dataset.do; if (!what) return;
    if (what === "reset") return restart();
    step += what === "next" ? 1 : -1; draw();
  });
  restart();
})();

// --- diagram: pages
(() => {
  const lab = $("#pages-lab"), SIZE = 3;
  let list, next, offset, after, reads, pages, deleted, added, note;
  function reset() { list = [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]; next = 11; offset = 0; after = Infinity; reads = { offset: {}, cursor: {} }; pages = 0; deleted = new Set(); added = new Set(); note = "Read the first page. Then add or delete an order and read on."; draw(); }
  const over = () => offset >= list.length && !list.some(n => n < after);
  function draw() {
    const end = over(), all = [...new Set([...list, ...deleted])].sort((a, b) => b - a), missed = [], twice = [];
    for (const kind of ["offset", "cursor"]) {
      const seen = reads[kind];
      $(`[data-r=${kind}]`, lab).innerHTML = all.map(n => {
        const count = seen[n] || 0; let cls = count ? "read" : "", tag = count ? "read" : "";
        if (count > 1) { cls = "twice"; tag = "read twice"; twice.push([kind, n]); }
        // passed over: a later row was read, this one existed from the start and was not
        if (!count && !added.has(n) && !deleted.has(n) && (end || Object.keys(seen).some(k => +k < n))) { cls = "missed"; tag = "missed"; missed.push([kind, n]); }
        if (added.has(n) && !count) tag = "new, not seen";
        if (deleted.has(n)) tag += tag ? ", deleted" : "deleted";
        return `<li class="${cls}"><span>Order ${n}</span><span>${tag}</span></li>`;
      }).join("");
    }
    const say = (l, verb, tail) => l.length ? ` ${l[0][0] === "offset" ? "Offset" : "Cursor"} ${verb} order ${l.map(x => x[1]).join(", ")}${tail}.` : "";
    $(".said", lab).textContent = note + say(missed, "missed", "") + say(twice, "read", " twice") + (end ? " Both readers are finished." : "");
    $("[data-do=read]", lab).disabled = end; $("[data-do=add]", lab).disabled = end || added.size >= 3;
    $("[data-do=del]", lab).disabled = end || !pages || deleted.size >= 3;
  }
  lab.addEventListener("click", e => {
    const what = e.target.closest("[data-do]")?.dataset.do; if (!what) return;
    if (what === "reset") return reset();
    if (what === "read") {
      const a = list.slice(offset, offset + SIZE), b = list.filter(n => n < after).slice(0, SIZE);
      a.forEach(n => { reads.offset[n] = (reads.offset[n] || 0) + 1; }); b.forEach(n => { reads.cursor[n] = (reads.cursor[n] || 0) + 1; });
      offset += SIZE; if (b.length) after = b.at(-1); pages++;
      note = `Page ${pages}. Offset got ${a.join(", ") || "nothing"}. Cursor got ${b.join(", ") || "nothing"}.`;
    }
    if (what === "add") { list.unshift(next); added.add(next); note = `Order ${next} arrived at the top. Every other order moved down one place.`; next++; }
    if (what === "del") {
      const gone = list.find(n => reads.offset[n] && reads.cursor[n]);
      list = list.filter(n => n !== gone); deleted.add(gone); note = `Order ${gone} was deleted. Every order below it moved up one place.`;
    }
    draw();
  });
  reset();
})();
