// --- diagram: crash
(() => {
  const lab = $("#crash-lab");
  // [simulate]
  function simulate(crash, miss) {
    const story = [], end = { jobs: 0, refunds: 0, results: 0, stuck: false }, say = (who, what, bad) => story.push([who, what, bad ? "missed" : ""]);
    const store = () => {
      if (end.jobs && miss !== "dedup") return say("App", "knows this event ID, stores nothing");
      end.jobs++; say("App", end.jobs > 1 ? "stores a second job" : "stores the job", end.jobs > 1);
    };
    say("Shop", "sends the event");
    if (miss === "order") {
      say("App", "answers 202");
      if (crash === "confirmed") { say("App", "dies. Nothing is stored", true); say("Shop", "has its 202 and never sends it again", true); return { story, end }; }
      store();
      if (crash === "stored") say("App", "dies and restarts. The job is on the disk");
    } else {
      store();
      if (crash === "stored") { say("App", "dies before the 202", true); say("Shop", "gets no answer, sends the event again"); store(); }
      say("App", "answers 202");
      if (crash === "confirmed") say("App", "dies and restarts. The job is on the disk");
    }
    for (let job = 1; job <= end.jobs; job++) {
      const which = end.jobs > 1 ? ` of job ${job}` : "";
      const refund = () => {
        const again = end.refunds > 0, twice = again && miss === "key";
        if (!again || twice) end.refunds++;
        say("Worker", twice ? "pays the refund again" : again ? "asks for the refund again, gets the first one" : "pays the refund", twice);
      };
      refund();
      if (crash === "paid" && job === 1) {
        say("Worker", "dies. The result is not saved", true);
        if (miss === "lease") { say("Job", "stays in running for ever", true); end.stuck = true; continue; }
        say("Job", "is free again when its lease ends, another worker takes it"); refund();
      }
      say("Worker", `saves the result${which} and queues the callback`);
      end.results++; say("Shop", `processes the result${which}`, end.results > 1);
      if (crash === "sent" && job === 1) {
        say("Worker", "dies. It has not noted that the callback arrived", true);
        if (miss === "lease") { say("Callback", "stays in running for ever", true); end.stuck = true; continue; }
        say("Worker", "sends the callback again after the lease");
        if (miss === "receiver") { end.results++; say("Shop", "processes the same result again", true); } else say("Shop", "knows this webhook-id, ignores it");
      }
    }
    return { story, end };
  }
  // [/simulate]
  function draw() {
    const [crash, miss] = $$("select", lab).map(s => s.value), { story, end } = simulate(crash, miss);
    const row = (name, n) => [name, n, n === 1 ? "read" : "missed"];
    const rows = [row("Jobs", end.jobs), row("Refunds paid", end.refunds), row("Results processed by the shop", end.results),
      ["Stuck in running", end.stuck ? "yes" : "no", end.stuck ? "missed" : ""]];
    $("[data-v=story]", lab).innerHTML = story.map(([a, b, c]) => `<li class="${c}"><span><b>${a}</b> ${b}</span></li>`).join("");
    $("[data-v=end]", lab).innerHTML = rows.map(([a, b, c]) => `<li class="${c}"><span>${a}</span><span>${b}</span></li>`).join("");
    const fine = end.jobs === 1 && end.refunds === 1 && end.results === 1 && !end.stuck, said = $(".said", lab);
    said.classList.toggle("bad", !fine);
    said.textContent = !end.jobs ? "The ticket is lost, and nobody knows it."
      : end.refunds > 1 ? "The customer has the money twice."
      : end.stuck && !end.results ? "The money is paid, but the shop never hears about it."
      : end.stuck ? "The shop has its result, but a job stays open for ever."
      : end.results > 1 ? "The shop processes two results for one ticket."
      : miss === "none" ? "One job, one refund, one result."
      : "This time it went well. The missing part only shows with another crash.";
  }
  lab.addEventListener("change", draw); draw();
})();
