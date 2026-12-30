
// --- diagram: jwt
(() => {
  const lab = $("#jwt-lab");
  const GOOD = { alg: "HS256", scope: "orders:read", exp: "in 40 s", iss: "our login", aud: "orders-api", signature: "matches" };
  const TOKENS = {
    good: [{}, null, ""],
    edited: [{ scope: "refunds:write", signature: "no match" }, "sig", "The attacker has given themselves the right to pay refunds."],
    none: [{ alg: "none", scope: "refunds:write", signature: "empty" }, "alg", "Anyone can write a token like this. It needs no key."],
    expired: [{ exp: "1 hour ago" }, "exp", "A token that leaked long ago still works."],
    iss: [{ iss: "staging login" }, "iss", "Staging users now have access to production."],
    aud: [{ aud: "billing-api" }, "aud", "Whoever holds a billing token can now read orders."],
  };
  const NAMES = { sig: "Signature", alg: "Algorithm", exp: "exp", iss: "iss", aud: "aud" };
  function draw() {
    const [change, flaw, harm] = TOKENS[$("select", lab).value], on = {};
    $$("[data-check]", lab).forEach(b => { on[b.dataset.check] = b.getAttribute("aria-pressed") === "true"; });
    const works = k => on[k] && (k !== "alg" || on.sig); // the algorithm matters only while signatures are checked
    const caught = flaw && works(flaw);
    $("[data-v=token]", lab).innerHTML = Object.entries({ ...GOOD, ...change }).map(([k, v]) => `<li class="${k in change ? "read" : ""}"><span>${k}</span><span>${v}</span></li>`).join("");
    $("[data-v=checks]", lab).innerHTML = Object.entries(NAMES).map(([k, n]) => {
      const failed = caught && k === flaw;
      return `<li class="${failed ? "missed" : works(k) ? "read" : ""}"><span>${n}</span><span>${failed ? "fails" : works(k) ? "passes" : on[k] ? "no effect" : "not checked"}</span></li>`;
    }).join("");
    const said = $(".said", lab), bad = flaw && !caught;
    said.textContent = caught ? `401. The check "${NAMES[flaw]}" refuses this token. The other checks did not notice anything.`
      : bad ? `200. The bad token gets in. ${harm}`
      : Object.keys(NAMES).every(works) ? "200. The token passes every check." : "200. A good token passes, so nothing looks wrong. Now try a bad one.";
    said.classList.toggle("bad", Boolean(bad));
  }
  lab.addEventListener("change", draw);
  lab.addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.do) $$("[data-check]", lab).forEach(x => x.setAttribute("aria-pressed", "true"));
    else b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true"));
    draw();
  });
  draw();
})();

// --- diagram: refresh
(() => {
  const lab = $("#refresh-lab"), ALL = [0, 1, 2, 3, 4];
  let step = 0, plan;
  function build() {
    const [client, login] = $$("select", lab).map(s => s.value), up = login === "up", frames = [];
    let calls = 0; const rows = ALL.map(() => ({ state: "token is old" }));
    const add = text => { frames.push({ text, calls, rows: rows.map(r => ({ ...r })) }); rows.forEach(r => { r.line = null; }); };
    const set = (ids, state, line = null, ok) => ids.forEach(i => { rows[i] = { state, line, ok: ok ?? rows[i].ok }; });
    const ask = ids => { calls += ids.length; set(ids, "asks for a token", "out"); };
    const got = ids => set(ids, "has a token", "back", true), failed = ids => set(ids, "503, fails", "back", false);
    add("Five requests arrive together. The shared token has just expired.");
    let result, bad = true;
    if (client === "none") {
      ask(ALL); add("Nobody knows about the others. All five log in at once.");
      if (up) {
        got([0, 1, 2]); set([3, 4], "429, must wait", "back"); add("The login server allows three at a time. Two requests get 429, although the secret is correct.");
        ask([3, 4]); add("After a pause, the last two try again.");
        got([3, 4]); add("All five have a token now, and each has a different one."); result = "7 logins for one token. With 50 requests, some never get through.";
      } else { failed(ALL); add("The server is down. It has just received five requests at once."); result = "5 failed logins at the same moment."; }
    } else {
      set([0], "has the lock"); set([1, 2, 3, 4], "waits"); add("Request 1 takes the lock. The others wait.");
      ask([0]); add("Request 1 logs in.");
      (up ? got : failed)([0]); add(up ? "Request 1 stores the new token and opens the lock." : "The login fails. Request 1 opens the lock.");
      if (up && client !== "lock") {
        set([1, 2, 3, 4], "finds the token", null, true); add("Each waiting request looks into the cache again. The token is there."); result = "1 login for all five requests."; bad = false;
      } else if (!up && client === "full") {
        set([1, 2, 3, 4], "fails at once", null, false); add("Each waiting request sees that a login failed a moment ago. It stops without another call."); result = "1 failed login. All five get a clear error quickly."; bad = false;
      } else {
        for (const i of [1, 2, 3, 4]) {
          ask([i]); add(client === "lock" ? `Request ${i + 1} gets the lock and logs in${up ? ", although a good token is already there" : " too"}.` : `Request ${i + 1} looks again, finds no token, and logs in too.`);
          (up ? got : failed)([i]); add(up ? `Request ${i + 1} replaces the good token with another one.` : `Request ${i + 1} fails as well.`);
        }
        result = up ? "5 logins, one after another. The last request waited for all of them." : "5 failed logins, one after another. The last request waited for all of them.";
      }
    }
    return { frames, result, bad };
  }
  function draw() {
    const { frames, result, bad } = plan, f = frames[step], end = step === frames.length - 1;
    $("svg", lab).innerHTML = `<text x="300" y="20" text-anchor="middle">Login server</text><line class="lane" x1="300" x2="300" y1="28" y2="226"/>` + f.rows.map((r, i) => {
      const y = 52 + i * 40, out = r.line === "out", a = out ? 100 : 296, b = out ? 296 : 100;
      const line = r.line ? `<line class="arrow now" x1="${a}" x2="${b}" y1="${y}" y2="${y}"/><path class="tip now" d="M${b} ${y}l${out ? -8 : 8} -5v10z"/>` : "";
      return `<text x="4" y="${y + 4}">Request ${i + 1}</text><line class="lane" x1="96" x2="296" y1="${y}" y2="${y}"/><text x="${r.line ? 198 : 104}" y="${y - 6}" ${r.line ? 'text-anchor="middle"' : ""}>${r.state}</text>${line}`;
    }).join("");
    $(".said", lab).textContent = `Step ${step} of ${frames.length - 1}. ${f.text}`;
    $("[data-v=calls]", lab).textContent = f.calls; $("[data-v=done]", lab).textContent = `${f.rows.filter(r => r.ok).length} of 5`;
    const r = $("[data-v=result]", lab); r.textContent = end ? result : "Keep stepping to see"; r.classList.toggle("bad", end && bad);
    $("[data-do=next]", lab).disabled = end; $("[data-do=back]", lab).disabled = step === 0;
  }
  const restart = () => { step = 0; plan = build(); draw(); };
  lab.addEventListener("change", restart);
  lab.addEventListener("click", e => {
    const what = e.target.closest("[data-do]")?.dataset.do; if (!what) return;
    if (what === "reset") return restart();
    step += what === "next" ? 1 : -1; draw();
  });
  restart();
})();
