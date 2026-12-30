
// --- diagram: gate
(() => {
  const lab = $("#gate-lab"), NAMES = ["Schema", "stop_reason", "Your rules", "Labelled sample"];
  // [which check stops it (-1: none needed), what the check does, what happens without it]
  const CASES = {
    fence: [0, "The API allows only JSON in your shape. The sentence cannot appear.", "json.loads crashes on the first word."],
    high: [0, "Only 1, 2, 3 and 4 are allowed. \"high\" cannot appear.", "The code compares text with a number and crashes."],
    cut: [1, "The reason is max_tokens. Your code discards the answer and names the cause.", "Pydantic fails with a puzzling JSON error that quotes the customer."],
    clash: [2, "The rule finds the contradiction and asks for one repair.", "The ticket waits for a person at the very end of the queue."],
    invent: [2, "The order number is not in the ticket. The rule asks for one repair.", "Somebody works on another customer's order."],
    wrong: [3, "A person labelled this ticket \"technical\". The comparison shows the error, for the sample only.", "An angry customer gets a thank-you note. No error appears anywhere."],
    good: [-1, "", ""],
  };
  const on = g => $(`[data-g="${g}"]`, lab).getAttribute("aria-pressed") === "true";
  function draw() {
    const [need, does, harm] = CASES[$("select", lab).value], caught = need >= 0 && on(need);
    $("[data-v=checks]", lab).innerHTML = NAMES.map((n, g) => {
      const state = !on(g) ? "off" : caught && g === need ? "stops it" : caught && g > need ? "not reached" : "sees no problem";
      return `<li class="${state === "stops it" || state === "sees no problem" ? "read" : ""}"><span>${n}</span><span>${state}</span></li>`;
    }).join("");
    const bad = need >= 0 && !caught;
    $("[data-v=end]", lab).innerHTML = need < 0 ? `<li class="read"><span>Correct labels</span></li>` : caught
      ? `<li class="read"><span>${["Clean data", "A clear error", "A repaired answer, or a person", "A measured error rate"][need]}</span></li>`
      : `<li class="missed"><span>${need < 2 ? "A crash" : "A wrong label that looks right"}</span></li>`;
    const said = $(".said", lab); said.classList.toggle("bad", bad);
    said.textContent = need < 0 ? "Every check lets it through. Checks must not get in the way of good answers." : caught ? does : `${harm} Only "${NAMES[need]}" would find this.`;
  }
  lab.addEventListener("change", draw);
  lab.addEventListener("click", e => {
    const b = e.target.closest("[data-g]"); if (!b) return;
    b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true")); draw();
  });
  draw();
})();

// --- diagram: repair
(() => {
  const lab = $("#repair-lab"), LAST = 8;
  let step = 0;
  // Numbers from the mock: 392 tokens for the first request, 173 more for each repair, 127 for each answer.
  const price = (i, o) => (i * 2 + o * 10) / 1e6;
  const repair = n => price(392 + 173 * n, 127);
  function plan(kind, limit) {
    if (kind === "cut") return [["max_tokens", price(392, 100), "bad", "The answer is cut off. The same limit would cut the next one too. The ticket goes to a person, and the limit needs a look."]];
    if (kind === "refuse") return [["refusal", price(392, 0), "bad", "Claude declined. There is nothing to correct. The ticket goes to a person."]];
    if (kind === "schema") return [["no usable output", price(392, 96), "", "The output did not match the schema. Discard it and send the same request again."],
      ["labels are fine", repair(0), "good", "The identical request worked. Both calls are billed."]];
    if (kind === "fix") return [["rule broken", repair(0), "", "needs_human is true, but the priority is 4. Send the answer back with exactly this problem."],
      ["labels are fine", repair(1), "good", "Corrected. The second request was longer, because it carried the first answer."]];
    const n = Math.min(limit, LAST);
    return Array.from({ length: n }, (_, i) => ["order not in ticket", repair(i), i === limit - 1 ? "bad" : "", i === limit - 1
      ? "Wrong again. The ticket has no order number, and no repair can add one. A person takes over."
      : limit > LAST && i > 0 ? `Attempt ${i + 1}, and nothing has changed except the bill. Each request is longer than the last.` : "The order number is not in the ticket. Send exactly this problem back."]);
  }
  function draw() {
    const [kind, limit] = $$("select", lab).map(s => s.value), steps = plan(kind, Number(limit)), now = steps[step - 1];
    $("[data-v=calls]", lab).innerHTML = steps.slice(0, step).map(([what, , mark], i) => `<li class="${mark === "bad" ? "missed" : "read"}"><span>Request ${i + 1}</span><span>${what}</span></li>`).join("") || "<li><span>None yet</span></li>";
    const sum = steps.slice(0, step).reduce((a, s) => a + s[1], 0), extra = steps.slice(1, step).reduce((a, s) => a + s[1], 0);
    $("[data-v=bill]", lab).innerHTML = `<li class="read"><span>All requests</span><span>$${sum.toFixed(6)}</span></li><li><span>After the first</span><span>$${extra.toFixed(6)}</span></li>`;
    const said = $(".said", lab), endless = kind === "stub" && Number(limit) > LAST && step === LAST;
    said.textContent = !now ? "The ticket goes out with the schema. Press Next step." : endless ? `${LAST} requests, and still no order number. We stop the drawing here. The code would not stop.` : now[3];
    said.classList.toggle("bad", endless || now?.[2] === "bad");
    $("[data-do=next]", lab).disabled = step === steps.length; $("[data-do=back]", lab).disabled = step === 0;
  }
  lab.addEventListener("change", () => { step = 0; draw(); });
  lab.addEventListener("click", e => {
    const what = e.target.closest("[data-do]")?.dataset.do; if (!what) return;
    step = what === "reset" ? 0 : step + (what === "next" ? 1 : -1); draw();
  });
  draw();
})();
