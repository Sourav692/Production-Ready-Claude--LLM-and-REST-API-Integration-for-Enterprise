
// --- diagram: loop
(() => {
  const lab = $("#loop-lab"), MAX_TURNS = 4;
  let step = 0;
  const get = id => `get_order(${id})`;
  // Claude's next move: calls, or an answer. A few fixed rules, like the mock.
  function claude(ask, many, error, made) {
    if (ask === "two") {
      const todo = [get("ord_0001"), get("ord_0021")].filter(c => !made.includes(c));
      return todo.length ? { calls: many === "one" ? todo.slice(0, 1) : todo } : { text: "ord_0021 was more expensive." };
    }
    if (ask === "missing") return !made.length ? { calls: [get("ord_9999")] }
      : error === "good" ? { text: "I cannot find ord_9999. Please check the number." } : { text: "It arrives tomorrow.", bad: "This is invented. The error said nothing, and Claude had to write something." };
    if (ask === "last") return !made.length || error === "bare" ? { calls: [get("ord_0000")], guess: !made.length }
      : !made.includes("list_orders(any)") ? { calls: ["list_orders(any)"] } : { text: "Your last order, ord_0241, is shipped." };
    return { calls: [get(`ord_000${made.length + 1}`)] };
  }
  function play(ask, many, error) {
    const steps = [], made = [];
    let turns = 0, input = 770, total = 0, dollars = 0;
    const add = (who, what, said, bad) => steps.push({ who, what, said, bad, turns, calls: made.length, input: turns ? total : 0, dollars });
    while (true) {
      const move = claude(ask, many, error, made), n = move.calls?.length ?? 0;
      turns++; total += input; dollars += (input * 2 + (100 + 10 * n) * 10) / 1e6;
      if (move.text) { add("Claude: end_turn", move.text, move.bad ?? "Claude has what it needs. The loop returns this text.", !!move.bad); return steps; }
      add("Claude: tool_use", move.calls.join(", "), move.guess ? "There is no ID in the question, so Claude guesses one. Nothing has run yet." : n > 1 ? "Two requests in one reply. Nothing has run yet." : "Claude asks and waits. Nothing has run yet.");
      const same = made.filter(c => c === move.calls[0]).length;
      if (turns >= MAX_TURNS || same >= 2) {
        const why = turns >= MAX_TURNS ? "max_turns" : "repeated_call";
        add("Your code", `AgentStopped: ${why}`, why === "max_turns" ? "The limit in this picture is 4 turns. The tool does not run, because nobody would read the result." : "The same call for the third time. A person takes over. The error text is the real problem.", true);
        return steps;
      }
      made.push(...move.calls);
      const failed = /9999|0000/.test(move.calls[0]) || (ask === "wander" && made.length > 1);
      input += 60 * n + 95 * n;
      add("Your code: tool_result", failed ? (error === "good" ? "no such order, try list_orders" : "Tool failed: ToolError") : n > 1 ? "2 results, 1 message" : "ok",
        failed ? (error === "good" ? "is_error is true, and the text tells Claude how to continue." : "is_error is true, but Claude learns nothing from it.") : "Your code has checked the name, the input and the owner. Then it ran the lookup. Everything goes back to Claude, with the whole history.");
    }
  }
  function draw() {
    const steps = play(...$$("select", lab).map(s => s.value));
    step = Math.min(step, steps.length);
    const now = steps[step - 1], over = step === steps.length;
    const list = rows => rows.map(([a, b, c]) => `<li class="${c ?? ""}"><span>${a}</span><span>${b}</span></li>`).join("");
    $("[data-v=history]", lab).innerHTML = list(steps.slice(0, step).map(s => [s.who, s.what, s.bad ? "missed" : "read"])) || "<li><span>Nothing yet</span></li>";
    $("[data-v=meter]", lab).innerHTML = list([["Turns", `${now?.turns ?? 0} of ${MAX_TURNS}`], ["Tool calls", now?.calls ?? 0],
      ["Input tokens, all turns", (now?.input ?? 0).toLocaleString("en")], ["Cost", `$${(now?.dollars ?? 0).toFixed(4)}`]]);
    const said = $(".said", lab); said.classList.toggle("bad", !!now?.bad);
    said.textContent = now?.said ?? "Press Next step. The question and the two tools go to Claude.";
    $("[data-do=next]", lab).disabled = over; $("[data-do=back]", lab).disabled = step === 0;
  }
  lab.addEventListener("change", () => { step = 0; draw(); });
  lab.addEventListener("click", e => {
    const what = e.target.closest("[data-do]")?.dataset.do; if (!what) return;
    step = what === "reset" ? 0 : step + (what === "next" ? 1 : -1); draw();
  });
  draw();
})();
