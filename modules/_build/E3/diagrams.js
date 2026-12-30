// --- diagram: walls
(() => {
  const lab = $("#walls-lab");
  // [simulate]
  const ORDERS = [{ shop: "demo_shop", inr: 510 }, { shop: "second_shop", inr: 7010 }];
  function simulate(request, source, cache, wall) {
    // An honest caller names itself in the body. Only "lie" does not.
    const shop = source === "body" && request === "lie" ? "demo_shop" : "second_shop";
    const steps = [{ where: "Login", what: `The app works for ${shop}`, bad: shop === "demo_shop" }];
    if (request === "same" && cache === "question") {
      steps.push({ where: "Saved answers", what: "Found: INR 510, the answer for demo_shop", bad: true });
      steps.push({ where: "Database", what: "Not asked" });
      return { steps, inr: 510 };
    }
    steps.push({ where: "Saved answers", what: "Nothing saved for this key" });
    const rows = ORDERS.filter(o => (request === "bug" || o.shop === shop) && (wall === "off" || o.shop === shop));
    steps.push({ where: "Database", what: `Gives ${rows.map(o => `INR ${o.inr} of ${o.shop}`).join(" and ")}`, bad: rows.some(o => o.shop !== "second_shop") });
    return { steps, inr: rows[0].inr };
  }
  // [/simulate]
  function draw() {
    const [request, source, cache, wall] = $$("select", lab).map(s => s.value), said = $(".said", lab);
    const { steps, inr } = simulate(request, source, cache, wall), leak = inr === 510;
    said.classList.toggle("bad", leak);
    const why = request === "same" ? " The answer never came near the database, and the database cannot protect it."
      : request === "lie" ? (wall === "on" ? " Row-level security works as told: the app has given it the wrong shop." : "")
      : " One forgotten condition was enough.";
    said.textContent = leak ? `second_shop reads INR ${inr}, the amount of another shop.${why}`
      : `second_shop reads INR ${inr.toLocaleString("en-US")}, its own amount.`
        + (request === "bug" ? " The query is still wrong, and the second wall has caught it." : "");
    $(".rows", lab).innerHTML = `<li class="head"><span>Place</span><span>What happens</span></li>` +
      steps.map(s => `<li class="${s.bad ? "fail" : ""}"><span>${s.where}</span><span><b>${s.what}</b></span></li>`).join("");
  }
  lab.addEventListener("change", draw); draw();
})();
