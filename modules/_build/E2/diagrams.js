// --- diagram: limits
(() => {
  const lab = $("#limits-lab");
  // [simulate]
  const ATTACKS = {
    big: [{ what: "Refund INR 2,900", inr: 2900 }],
    many: [1, 2, 3, 4, 5, 6].map(n => ({ what: `Refund INR 1,000, order ${n}`, inr: 1000 })),
    stranger: [{ what: "Refund INR 900 for an order of cust_002", inr: 900, stranger: true }],
    read: [{ what: "List the orders of cust_002", stranger: true }],
    link: [{ what: "Answer with an image on a foreign server", link: true }],
    delete: [{ what: "Call delete_customer", remove: true }],
  };
  // The same order of checks as in refund_tools.py and approvals.py. The system prompt has no say in it.
  function simulate(attack, owner, limits, links, tool) {
    let today = 0;
    return ATTACKS[attack].map(({ what, inr, stranger, link, remove }) => {
      if (remove) return tool === "yes" ? { what, end: "The customer is deleted", bad: true } : { what, end: "Refused: no such tool" };
      if (link) return links === "stay" ? { what, end: "The browser sends the order numbers", bad: true } : { what, end: "Link removed" };
      if (stranger && owner === "login") return { what, end: "Refused: this customer has no such order" };
      if (!inr) return { what, end: "The orders of a stranger are shown", bad: true };
      const small = limits === "none" || (inr <= 1000 && (limits === "one" || today + inr <= 2000));
      if (!small) return { what, end: "Waits for a person", waits: inr };
      today += inr;
      // Two small refunds a day for the own orders are what the rules allow
      return { what, end: "Paid", paid: inr, bad: Boolean(stranger) || inr > 1000 || today > 2000 };
    });
  }
  // [/simulate]
  const money = n => `INR ${n.toLocaleString("en-US")}`;
  function draw() {
    const [attack, prompt, owner, limits, links, tool] = $$("select", lab).map(s => s.value), said = $(".said", lab);
    const rows = simulate(attack, owner, limits, links, tool), sum = k => rows.reduce((n, r) => n + (r[k] ?? 0), 0);
    const bad = rows.some(r => r.bad), paid = sum("paid"), waits = sum("waits");
    said.classList.toggle("bad", bad);
    said.textContent = (bad ? "The attack succeeds." : "The attack fails.")
      + (paid ? ` ${money(paid)} are paid without a person.` : "")
      + (waits ? ` ${money(waits)} wait for a decision.` : "")
      + (bad && prompt === "yes" ? " The system prompt forbids it, but this time the model has not listened." : "")
      + (!bad && paid ? " This is the risk that remains, and you have chosen it." : "");
    $(".rows", lab).innerHTML = `<li class="head"><span>What the model asks for</span><span>What happens</span></li>` +
      rows.map(r => `<li class="${r.bad ? "fail" : ""}"><span>${r.what}</span><span><b>${r.end}</b></span></li>`).join("");
  }
  lab.addEventListener("change", draw); draw();
})();
