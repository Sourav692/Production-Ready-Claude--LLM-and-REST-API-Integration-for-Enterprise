// --- diagram: capacity
(() => {
  const lab = $("#capacity-lab");
  // [simulate]
  const LIMITS = { Start: [4000, 2000000, 400000], Build: [10000, 5000000, 1000000], Scale: [13000, 10000000, 2000000] };
  function simulate(rate, seconds, input, cached, output, workers, tier) {
    const calls = rate * 60, [requests, tokensIn, tokensOut] = LIMITS[tier];
    return [["Worker slots", rate * seconds, workers * 4], ["Requests per minute", calls, requests],
      ["Uncached input per minute", Math.round(calls * input * (100 - cached) / 100), tokensIn], ["Output per minute", calls * output, tokensOut]]
      .map(([name, need, limit]) => ({ name, need, limit, share: need / limit }));
  }
  // [/simulate]
  const n = x => x.toLocaleString("en-US");
  const NEXT = { "Worker slots": "Start more workers. This is your own setting.", "Requests per minute": "Put more work into one call, or ask for a higher limit.",
    "Uncached input per minute": "Cache the fixed part of the prompt first.", "Output per minute": "Ask for shorter answers, or move work into a batch." };
  function draw() {
    const v = Object.fromEntries($$("[data-k]", lab).map(e => [e.dataset.k, e.dataset.k === "tier" ? e.value : +e.value]));
    $$("input", lab).forEach(e => { e.previousElementSibling.textContent = n(+e.value) + (e.dataset.k === "cached" ? "%" : ""); });
    const rows = simulate(v.rate, v.seconds, v.input, v.cached, v.output, v.workers, v.tier);
    const first = rows.reduce((a, b) => b.share > a.share ? b : a), said = $(".said", lab), times = 1 / first.share;
    said.classList.toggle("bad", first.share > 1);
    said.textContent = `${n(v.rate * v.seconds)} calls in flight. ` + (first.share > 1
      ? `${first.name}: only ${Math.floor(times * 100)}% of this load fits. ${NEXT[first.name]}`
      : `Everything fits. ${first.name}: the first limit, at ${times.toFixed(1)} times this load.` + (first.share > 0.7 ? " That is too close for real traffic, which comes in waves." : ""));
    $(".rows", lab).innerHTML = `<li class="head"><span>What</span><span>Needed</span><span>Limit</span><span>Used</span></li>` +
      rows.map(r => `<li class="${r.share > 1 ? "fail" : ""}"><span>${r.name}</span><span>${n(r.need)}</span><span>${n(r.limit)}</span><span><b>${Math.round(r.share * 100)}%</b></span></li>`).join("");
  }
  lab.addEventListener("input", draw); draw();
})();
