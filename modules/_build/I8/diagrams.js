// --- diagram: import
(() => {
  const lab = $("#import-lab");
  // [simulate]
  const NONE = "no payment";
  const YESTERDAY = { ord_0001: "pending", ord_0002: "received" };
  const TODAY = { ord_0001: "received", ord_0002: "returned", ord_0003: "received", ord_0004: "pending" };
  // Gives {day, rows: {order: status}, story, repaired}. day is the date that the agent will name.
  function simulate(night, marker, count, once, newer) {
    const before = { day: "yesterday", rows: { ...YESTERDAY } };
    const half = { ord_0001: TODAY.ord_0001, ord_0002: TODAY.ord_0002 };
    if (night === "early") return marker
      ? { ...before, story: "There is no .done file yet, so the import waits. The next run finds the whole file." }
      : { day: "today", rows: { ...YESTERDAY, ...half }, story: "The import has read the two rows that were there. Two more arrived a minute later. Without a .done file, there is also no promised number to compare with." };
    if (night === "cut") return count
      ? { ...before, story: "The marker promises 4 rows, and the file has 2. Nothing is loaded, and a person is called." }
      : { day: "today", rows: { ...YESTERDAY, ...half }, story: "The marker is there, so the import begins. Nobody notices that two rows are missing." };
    if (night === "crash") return once
      ? { day: "today", rows: { ...TODAY }, story: "Two rows were written when the program died. The database removes them, and the second run loads the whole file." }
      : { day: "today", rows: { ...YESTERDAY, ...half }, story: "The note \"file seen\" and two rows were already saved. The second run finds the note and skips the file, tonight and every other night." };
    if (night === "late") return newer
      ? { day: "today", rows: { ...TODAY, ...YESTERDAY }, story: "The old file has replaced two newer rows." }
      : { day: "today", rows: { ...TODAY }, story: "The old file is loaded, but its two rows are older than ours, so ours stay." };
    return { day: "today", rows: { ...TODAY }, story: "The file is complete and is loaded once." };
  }
  function compare(run) {
    const truth = run.day === "today" ? TODAY : YESTERDAY;
    return Object.keys(TODAY).map(order => ({ order, bank: truth[order] ?? NONE, says: run.rows[order] ?? NONE }))
      .map(r => ({ ...r, right: r.bank === r.says }));
  }
  // [/simulate]
  function draw() {
    const [night, marker, count, once, newer] = $$("select", lab).map(s => s.value), said = $(".said", lab);
    const run = simulate(night, marker === "yes", count === "yes", once === "yes", newer === "yes");
    const rows = compare(run), wrong = rows.filter(r => !r.right).length;
    said.classList.toggle("bad", wrong > 0);
    said.textContent = `${run.story} ` + (wrong ? `${wrong} of 4 answers are wrong, and the agent says "as of today" with them.`
      : `Every answer is right for its date, "as of ${run.day}".`);
    $(".rows", lab).innerHTML = `<li class="head"><span>Order</span><span>The bank, until ${run.day}</span><span>The agent</span></li>` +
      rows.map(r => `<li class="${r.right ? "" : "fail"}"><span>${r.order}</span><span>${r.bank}</span><span>${r.right ? r.says : `<b>${r.says}</b>, wrong`}</span></li>`).join("");
  }
  lab.addEventListener("change", draw); draw();
})();
