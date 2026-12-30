
// --- diagram: loop
(() => {
  const lab = $("#loop-lab"), WAIT = 5;
  function draw() {
    const wrong = $("select", lab).value === "wrong", t = Number($("input", lab).value);
    $("output", lab).textContent = `${t} s`;
    const states = [0, 1, 2].map(i => {
      const start = wrong ? i * WAIT : 0;
      return t >= start + WAIT ? "answered" : t >= start ? "waiting for Claude" : "not even sent";
    });
    $("[data-v=calls]", lab).innerHTML = states.map((s, i) => `<li class="${s === "answered" ? "read" : s === "not even sent" ? "missed" : ""}"><span>Caller ${i + 1}</span><span>${s}</span></li>`).join("");
    const open = states.some(s => s !== "answered"), stuck = wrong && open;
    $("[data-v=rest]", lab).innerHTML = [["Health check", stuck ? "no answer" : "ok"], ["New requests", stuck ? "nobody looks" : "accepted"], ["Other streams", stuck ? "frozen" : "running"]]
      .map(([n, s]) => `<li class="${stuck ? "missed" : "read"}"><span>${n}</span><span>${s}</span></li>`).join("");
    const said = $(".said", lab), count = states.filter(s => s === "answered").length;
    said.classList.toggle("bad", stuck);
    said.textContent = !open ? (wrong ? "Finished after 15 seconds. Each call waited for the one before." : t >= WAIT ? "Finished after 5 seconds. All three waited at the same time." : "")
      : stuck ? `Caller ${count + 1} holds the event loop. The CPU does nothing, and nobody else gets a turn.`
      : "Three requests are on their way. The event loop is free for everything else.";
  }
  lab.addEventListener("input", draw);
  draw();
})();

// --- diagram: endings
(() => {
  const lab = $("#end-lab"), WORDS = ["You will get", "a full refund", "only if the parcel", "was returned."];
  // [pieces that arrive, what Claude's side does, what the SDK shows, code for the caller]
  const ENDS = {
    done: [4, "stop_reason: end_turn", "", ""],
    limit: [2, "stop_reason: max_tokens", "no exception", "needs_person"],
    refusal: [2, "stop_reason: refusal", "no exception", "needs_person"],
    error: [2, "error: overloaded_error", "an exception", "busy"],
    drop: [2, "connection lost", "an exception", "busy"],
    silent: [2, "connection closed, no stop_reason", "no exception", "busy"],
  };
  let step = 0;
  function draw() {
    const [kind, who] = $$("select", lab).map(s => s.value), [n, ending, sdk, code] = ENDS[kind], last = n + 3;
    const rows = [["200 OK", "started"], ...WORDS.slice(0, n).map(w => ["delta", w]), ["from Claude", ending]];
    // Without a check of stop_reason, everything that raises no exception is called done.
    const saysDone = kind === "done" || who === "naive" && sdk === "no exception";
    rows.push(saysDone ? ["done", "complete"] : ["error", code]);
    $("[data-v=events]", lab).innerHTML = rows.slice(0, step).map(([a, b], i) => `<li class="${a === "error" || i === n + 1 && kind !== "done" ? "missed" : "read"}"><span>${a}</span><span>${b}</span></li>`).join("") || "<li><span>Nothing yet</span></li>";
    const text = WORDS.slice(0, Math.max(0, Math.min(step - 1, n))).join(" "), over = step === last, wrong = over && saysDone && kind !== "done";
    const button = !over ? "off" : saysDone ? "on" : "off";
    $("[data-v=screen]", lab).innerHTML = `<li><span>${over && !saysDone ? "(text removed)" : text || "(empty)"}</span></li><li class="${wrong ? "missed" : button === "on" ? "read" : ""}"><span>Button "Send"</span><span>${button}</span></li>`;
    const said = $(".said", lab); said.classList.toggle("bad", wrong);
    said.textContent = step === 0 ? "Press Next event." : step === 1 ? "The status is out. It cannot be changed any more."
      : step <= n + 1 ? "A piece of text. It reads well, and nobody can tell whether it is all." : step === n + 2
      ? (kind === "done" ? "Claude says that the answer is finished." : `This is the end, and the SDK shows ${sdk}.`)
      : wrong ? "The server never looked at stop_reason and promised a full refund." : saysDone ? "Checked and complete. Now the reply may be sent."
      : `The reply is marked as incomplete.${who === "naive" ? " This ending raises an exception, so even simple code notices it." : ""}`;
    $("[data-do=next]", lab).disabled = step === last; $("[data-do=back]", lab).disabled = step === 0;
  }
  lab.addEventListener("change", () => { step = 0; draw(); });
  lab.addEventListener("click", e => {
    const what = e.target.closest("[data-do]")?.dataset.do; if (!what) return;
    step = what === "reset" ? 0 : step + (what === "next" ? 1 : -1); draw();
  });
  draw();
})();
