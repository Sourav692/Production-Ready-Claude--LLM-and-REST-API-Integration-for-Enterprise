// --- diagram: queue
(() => {
  const lab = $("#queue-lab"), AT_WORK = 20, NEEDS = 40, DEADLINE = 900, STEP = 600, END = 12; // time in tenths of a second
  let state;
  const fresh = () => ({ t: 0, steps: 0, arrived: 0, queue: [], work: [], last: null });
  function run(s, rate, places) {
    const sum = { ok: 0, late: 0, no: 0, wasted: 0 };
    for (let i = 0; i < STEP; i++) {
      s.t++;
      s.work = s.work.filter(w => {
        if (s.t - w.start >= NEEDS) { sum.ok++; return false; }
        if (s.t - w.came >= DEADLINE) { sum.late++; sum.wasted += s.t - w.start > NEEDS / 2 ? 2 : 1; return false; }
        return true;
      });
      while (s.queue.length && s.t - s.queue[0] >= DEADLINE) { s.queue.shift(); sum.late++; }
      while (s.arrived < s.t * rate / 10) {
        s.arrived++;
        if (places && s.queue.length + s.work.length >= AT_WORK + places) sum.no++; else s.queue.push(s.t);
      }
      while (s.queue.length && s.work.length < AT_WORK) s.work.push({ came: s.queue.shift(), start: s.t });
    }
    s.steps++; s.last = sum;
  }
  function draw() {
    const { last } = state;
    const list = rows => rows.map(([a, b, c]) => `<li class="${c ?? ""}"><span>${a}</span><span>${b}</span></li>`).join("");
    const waits = state.queue.length ? Math.round((state.t - state.queue[0]) / 10) : 0;
    $("[data-v=now]", lab).innerHTML = list([["Time", `minute ${state.steps}`], ["At work", `${state.work.length} of ${AT_WORK}`],
      ["Waiting", state.queue.length], ["The first in the queue has waited", `${waits} s`, waits > 60 ? "missed" : ""]]);
    $("[data-v=last]", lab).innerHTML = list([["Answered", last?.ok ?? 0, last?.ok ? "read" : ""], ["Too late, 504", last?.late ?? 0, last?.late ? "missed" : ""],
      ["Refused at once, 503", last?.no ?? 0], ["Calls to Claude without an answer", last?.wasted ?? 0, last?.wasted ? "missed" : ""]]);
    const said = $(".said", lab); said.classList.toggle("bad", !!last && last.late > 0);
    said.textContent = !last ? "20 requests can be at work. Each needs 4 seconds, which makes 5 answers per second. After 90 seconds, a request is over."
      : last.late && !last.ok ? "All places are busy, and nobody gets an answer. Every request starts so late that its time runs out in the middle."
      : last.late ? "The queue has eaten the time. Requests now run out of it."
      : last.no ? "Some hear no at once and can come back. All others get an answer after a few seconds."
      : state.queue.length > 25 ? "Everybody still gets an answer. Look at the queue: each new request waits longer than the one before."
      : "Everybody gets an answer.";
    $("[data-do=next]", lab).disabled = state.steps >= END;
  }
  lab.addEventListener("change", () => { state = fresh(); draw(); });
  lab.addEventListener("click", e => {
    const what = e.target.closest("[data-do]")?.dataset.do; if (!what) return;
    if (what === "reset") state = fresh(); else run(state, ...$$("select", lab).map(s => +s.value));
    draw();
  });
  state = fresh(); draw();
})();
