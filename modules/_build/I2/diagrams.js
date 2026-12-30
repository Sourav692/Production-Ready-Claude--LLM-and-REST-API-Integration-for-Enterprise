// --- diagram: keys
(() => {
  const lab = $("#keys-lab");
  let step = 0;
  const makeKey = (kind, attempt, run, amount) => ({ random: `random-${attempt}`, tool: `toolu_${run === 1 ? "7Kq" : "x2M"}`,
    amount: `ticket_501/ord_0001/${amount}`, action: "ticket_501/ord_0001" })[kind];
  function play(kind, trouble) {
    const steps = [], keys = {}, refunds = [];
    const add = (who, what, said, bad) => steps.push({ who, what, said, bad, refunds: [...refunds], keys: { ...keys } });
    // The server, with the rules of lesson 3.
    function server(key, amount) {
      if (!(key in keys)) { keys[key] = amount; refunds.push(amount); return "new"; }
      return keys[key] === amount ? "replay" : "refused";
    }
    const first = makeKey(kind, 1, 1, 100), again = trouble !== "lost", amount = trouble === "other" ? 110 : 100;
    add("Program", `refund 100, key ${first}`, "The first request is on its way.");
    server(first, 100);
    add("Orders API", "pays 100, saves the key", "The refund and the key are saved in one transaction.");
    if (again) {
      add("Program", "is killed", "The answer comes back to a program that no longer exists. Nobody knows that the refund worked.");
      add("Queue", "starts the ticket again", trouble === "other" ? "A new conversation with Claude. This time, Claude asks for 110." : "A new conversation with Claude, with a new tool_use_id. Claude asks for the same refund.");
    } else add("Network", "loses the answer", "The program sees a timeout. It does not know whether the refund worked, and it repeats the request.");
    const second = makeKey(kind, 2, again ? 2 : 1, amount);
    add("Program", `refund ${amount}, key ${second}`, second === first ? "The same action has the same key." : "This key is new. The server cannot know that it is the same action.", second !== first);
    const end = server(second, amount);
    if (end === "new") add("Orders API", `pays ${amount}`, `Two refunds for one ticket. The customer has INR ${100 + amount}.`, true);
    else if (end === "replay") add("Orders API", "sends the first answer again", "The key is known and the content is the same. Nothing is paid, and the program finally has its answer.");
    else add("Orders API", "422, pays nothing", "The key is known, but the amount is different. The server refuses, and a person can look at it.");
    return steps;
  }
  function draw() {
    const steps = play(...$$("select", lab).map(s => s.value));
    step = Math.min(step, steps.length);
    const now = steps[step - 1], refunds = now?.refunds ?? [];
    const list = rows => rows.map(([a, b, c]) => `<li class="${c ?? ""}"><span>${a}</span><span>${b}</span></li>`).join("");
    $("[data-v=history]", lab).innerHTML = list(steps.slice(0, step).map(s => [s.who, s.what, s.bad ? "missed" : "read"])) || "<li><span>Nothing yet</span></li>";
    $("[data-v=saved]", lab).innerHTML = list([["Refunds", refunds.length, refunds.length > 1 ? "missed" : ""], ["Paid in total", `INR ${refunds.reduce((a, b) => a + b, 0)}`, refunds.length > 1 ? "missed" : ""],
      ...Object.entries(now?.keys ?? {}).map(([key, amount]) => [`Key ${key}`, `amount ${amount}`])]);
    const said = $(".said", lab); said.classList.toggle("bad", !!now?.bad);
    said.textContent = now?.said ?? "Press Next step. The customer of ticket_501 should get INR 100 back, once.";
    $("[data-do=next]", lab).disabled = step === steps.length; $("[data-do=back]", lab).disabled = step === 0;
  }
  lab.addEventListener("change", () => { step = 0; draw(); });
  lab.addEventListener("click", e => {
    const what = e.target.closest("[data-do]")?.dataset.do; if (!what) return;
    step = what === "reset" ? 0 : step + (what === "next" ? 1 : -1); draw();
  });
  draw();
})();
