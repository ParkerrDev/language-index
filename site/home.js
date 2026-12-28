"use strict";

(() => {
  const { el, fmt, against, measures, logo, chart, tabs, load, root, picked, tool, icon } = LI;
  const { langs, summary, families, programs, excluded } = LI.data;
  const $ = id => document.getElementById(id);
  const base = langs.find(l => l.n === "C");
  const by = slug => langs.find(l => l.s === slug);
  const query = new URLSearchParams(location.search);
  const foot = `Edition ${summary.edition} · ${summary.date} · ${location.host}`;
  const named = part => `language-index-${part}-edition-${summary.edition}`;

  // Run it locally: the panel opens in place, and the command follows the chosen mode.
  const runModes = [
    { key: "", label: "Benchmark", note: "Times every program in two sessions and prints a ranked table." },
    { key: " --check", label: "Check answers only", note: "Runs every program on fresh inputs and compares the answers. No timing." },
  ];
  const runCommand = $("run-command");
  const pickRun = mode => {
    runCommand.textContent = runCommand.dataset.base + mode.key;
    $("run-note").textContent = mode.note;
  };
  tabs($("run-mode"), runModes, "", pickRun);
  pickRun(runModes[0]);
  const showRun = open => {
    $("run").hidden = !open;
    $("run-open").setAttribute("aria-expanded", String(open));
  };
  $("run-open").addEventListener("click", () => showRun($("run").hidden));
  if (location.hash === "#run") showRun(true);

  // Startup is measured apart from the index and scored against C the same way.
  const startup = { key: "startup", label: "Startup", head: "Startup (ms)", title: "Startup",
    note: "Milliseconds to start, answer one input and exit. Not part of the index. Taller is faster.",
    score: (v, c) => against(v[7], c[7]), text: v => fmt.msn(v[7]) };
  const wide = [...measures, startup];
  const all = langs.map(l => ({ lang: l, v: [...LI.values(l), l.st] }));
  const baseRow = all.find(r => r.lang === base).v;

  // How things are drawn is the reader's own choice: it stays on this device and out of links.
  const look = { label: 12, values: true, ref: true, names: "frontier" };
  try { Object.assign(look, JSON.parse(localStorage.getItem("look") || "{}")); } catch {}
  const keepLook = () => { try { localStorage.setItem("look", JSON.stringify(look)); } catch {} };

  // What is shown is part of the address, so the address bar and every copied link reopen the same view.
  const axisKeys = ["index", "speed", "memory", "code", "startup"];
  const state = {
    m: wide.some(m => m.key === query.get("m")) ? query.get("m") : "index",
    scope: query.get("s") || "", q: query.get("q") || "",
    y: axisKeys.includes(query.get("y")) ? query.get("y") : "speed",
    x: axisKeys.includes(query.get("x")) ? query.get("x") : "code",
    front: query.get("f") === "all" ? "all" : "two",
    a: by(query.get("a")) || langs[0], b: by(query.get("b")) || base,
  };
  if (state.x === state.y) state.x = state.y === "code" ? "speed" : "code";
  if (state.a === state.b) state.b = state.a === base ? langs[0] : base;
  function address() {
    const parts = [];
    const put = (k, v) => parts.push(k + "=" + encodeURIComponent(v).replace(/%2C/g, ",").replace(/%3A/g, ":"));
    const overall = new URLSearchParams(location.search);
    for (const key of ["device", "view", "filter", "metric", "single"]) if (overall.has(key)) put(key, overall.get(key));
    if (state.m !== "index") put("m", state.m);
    if (picked.query()) parts.push(picked.query());
    if (state.scope) put("s", state.scope);
    if (state.q) put("q", state.q);
    if (state.y !== "speed" || state.x !== "code") { put("y", state.y); put("x", state.x); }
    if (state.front !== "two") put("f", state.front);
    if (state.a !== langs[0] || state.b !== base) { put("a", state.a.s); put("b", state.b.s); }
    return location.pathname + (parts.length ? "?" + parts.join("&") : "");
  }
  const sync = () => history.replaceState(null, "", address() + location.hash);
  const share = id => tool("link", "Copy link", async () => {
    const url = location.origin + address() + "#" + id;
    if (!await LI.copyText(url)) prompt("Copy this link", url);
    return "Link copied";
  });
  const saving = (name, label, run) => tool(name, label, async () => {
    try { return await run(); } catch { return "Could not save"; }
  });

  // A settings button whose panel opens under it.
  function settings(build) {
    const wrap = el("div", { class: "picker end" });
    const button = el("button", { class: "tool", type: "button", "aria-label": "Display settings", "data-tip": "Display settings", "aria-haspopup": "dialog" }, icon("settings"));
    LI.popover(wrap, button, () => el("div", { class: "pop opts", role: "dialog", "aria-label": "Display settings" }, build()));
    wrap.append(button);
    return wrap;
  }
  function flip(text, key, apply) {
    const input = el("input", { type: "checkbox", role: "switch" });
    input.checked = look[key];
    input.addEventListener("change", () => { look[key] = input.checked; keepLook(); apply(); });
    return el("label", { class: "opt" }, el("span", { text }), input);
  }

  // Three leaders ------------------------------------------------------------
  $("highlights").replaceChildren(...measures.slice(1).map(m => {
    const box = el("div", { class: "scroller" });
    chart(box, all, m, { limit: 10 });
    return el("div", { class: "panel" },
      el("h2", {}, el("i", { class: "dot" }), { speed: "Fastest", memory: "Smallest in memory", code: "Least code" }[m.key]),
      el("p", { class: "sub", text: { speed: "Milliseconds for one run", memory: "Peak megabytes of one run", code: "Tokens of source per program" }[m.key] }), box);
  }));

  // Every language ------------------------------------------------------------
  let measure = wide.find(m => m.key === state.m), shown = [];
  const place = LI.rail($("chart"));
  const chartNote = () => measure.note + " The dashed line is C.";
  function draw() {
    $("chart-title").textContent = measure.title;
    $("chart-note").textContent = chartNote();
    shown = chart($("chart"), all.filter(r => picked.has(r.lang)), measure, { base: baseRow, look });
    place();
  }
  // Display settings restyle the bars in place, so the chart keeps its scroll position.
  function restyle() {
    const cols = $("chart").querySelector(".cols");
    if (!cols) return;
    cols.classList.toggle("novals", !look.values);
    cols.classList.toggle("noref", !look.ref);
    cols.style.setProperty("--label", look.label + "px");
  }
  tabs($("chart-measure"), wide, state.m, m => { measure = m; state.m = m.key; draw(); sync(); });
  LI.selector($("chart-select"));
  $("chart-tools").append(
    settings(() => {
      const size = el("input", { type: "range", min: 10, max: 15, step: 1, value: look.label, "aria-label": "Label size" });
      const out = el("output", { text: look.label + "px" });
      size.addEventListener("input", () => { look.label = +size.value; out.textContent = look.label + "px"; keepLook(); restyle(); });
      return [el("label", { class: "opt" }, el("span", { text: "Label size" }), size, out),
        flip("Values on bars", "values", restyle), flip("C line", "ref", restyle)];
    }),
    share("chart-panel"),
    saving("image", "Download image", async () => {
      if (!shown.length) return null;
      LI.download(named(measure.key) + ".png", await Shot.bars({ title: measure.title, note: chartNote(), foot, rows: shown, measure, look }));
      return "Image saved";
    }),
    tool("data", "Download data", () => {
      if (!shown.length) return null;
      LI.csv(named(measure.key) + ".csv",
        ["place", "language", "version", "index", "speed_score", "memory_score", "code_score", "ms_per_run", "peak_mb", "tokens_per_program", "startup_ms"],
        shown.map(({ lang, v }, i) => [i + 1, lang.n, lang.v, ...v.slice(0, 4), v[4], +(v[5] / 1024).toFixed(3), v[6], v[7]]));
      return "Data saved";
    }));
  // A mouse wheel has no sideways axis, so let it move the chart while there is somewhere to go.
  $("chart").addEventListener("wheel", e => {
    const box = e.currentTarget;
    if (Math.abs(e.deltaX) >= Math.abs(e.deltaY) || e.shiftKey) return;
    const next = box.scrollLeft + e.deltaY;
    if (next < 0 || next > box.scrollWidth - box.clientWidth) return;
    e.preventDefault();
    box.scrollLeft = next;
  }, { passive: false });

  // Leaderboard ---------------------------------------------------------------
  let rows = all, sort = "index", down = true, scoped = false, listed = [];
  const scope = $("scope"), filter = $("filter");
  scope.append(new Option(`All ${summary.programs} programs`, ""));
  const kinds = el("optgroup", { label: "A kind of program" });
  families.forEach(f => kinds.append(new Option(f, "f:" + f)));
  const single = el("optgroup", { label: "One program" });
  programs.forEach(p => single.append(new Option(p.title, "t:" + p.id)));
  scope.append(kinds, single);
  filter.value = state.q;

  function head() {
    const cols = wide.filter(c => !(scoped && c.key === "startup"));
    const cell = (key, label) => el("th", { scope: "col", "aria-sort": sort === key ? (down ? "descending" : "ascending") : null },
      el("button", { type: "button", text: label, onclick: () => { down = sort === key ? !down : true; sort = key; render(); } }));
    $("board").tHead.replaceChildren(el("tr", {}, el("th", { scope: "col", text: "#" }), cell("name", "Language"), ...cols.map(c => cell(c.key, c.head))));
    return cols;
  }
  // The part of the name that was typed is marked, so it is clear why a row is there.
  function lit(name, text) {
    const term = text.toLowerCase().split(",").map(t => t.trim()).filter(Boolean).find(t => name.toLowerCase().includes(t));
    if (!term) return [name];
    const at = name.toLowerCase().indexOf(term);
    return [name.slice(0, at), el("mark", { text: name.slice(at, at + term.length) }), name.slice(at + term.length)];
  }

  function render() {
    const cols = head();
    const q = filter.value.trim();
    const c = rows.find(r => r.lang === base).v;
    const scored = rows.map(r => ({ ...r, s: cols.map(m => m.score(r.v, c)) }));
    const rank = new Map(scored.slice().sort((a, b) => b.v[0] - a.v[0]).map((r, i) => [r.lang.s, scoped ? i + 1 : r.lang.r]));
    const best = cols.map((m, i) => Math.max(...scored.map(r => r.s[i])));
    const at = cols.findIndex(m => m.key === sort);
    const order = scored.slice().sort((a, b) => sort === "name" ? a.lang.n.localeCompare(b.lang.n) : b.s[at] - a.s[at]);
    if (!down) order.reverse();
    listed = order.filter(r => picked.has(r.lang) && LI.matches(r.lang, q));
    $("board").tBodies[0].replaceChildren(...listed.map(({ lang, v, s }) => {
      const href = root + "languages/" + lang.s + "/";
      const tr = el("tr", { class: lang.n === "C" ? "base" : null },
        el("td", { class: "rank", text: rank.get(lang.s) }),
        el("td", {}, el("a", { class: "who", href }, logo(lang), el("span", {}, lit(lang.n, q)), lang.n === "C" ? el("span", { class: "tag", text: "baseline" }) : null, el("small", { text: lang.v }))),
        ...cols.map((m, i) => el("td", { class: s[i] === best[i] ? "win" : null },
          el("span", { class: "cell" + (m.key === "index" ? " lead" : ""), style: `--w:${s[i].toFixed(1)}` + (lang.c ? `;--c:${lang.c}` : "") },
            el("b", { text: m.text(v) }), el("i")))));
      tr.addEventListener("click", e => { if (!e.target.closest("a") && !getSelection().toString()) location.href = href; });
      return tr;
    }));
    $("board-count").textContent = q ? `${listed.length} of ${picked.count()}` : "";
    const empty = $("board-empty");
    empty.hidden = listed.length > 0;
    if (!listed.length) empty.replaceChildren(...(picked.count()
      ? [`No language matches “${q}”. `, el("button", { class: "linkish", type: "button", text: "Clear the search", onclick: () => { filter.value = ""; state.q = ""; render(); sync(); filter.focus(); } })]
      : ["No languages are selected. ", el("button", { class: "linkish", type: "button", text: "Show all", onclick: () => picked.set(() => true) })]));
    $("board-note").textContent = (scoped ? scope.selectedOptions[0].text + ". " : "Typical result across all programs. ") +
      "Half a bar equals C. Select a column to sort.";
  }
  async function rescope() {
    const [kind, key] = [scope.value.slice(0, 1), scope.value.slice(2)];
    if (!kind) { rows = all; scoped = false; }
    else {
      const table = (await load("scopes.json"))[kind === "f" ? "families" : "tasks"][key];
      rows = langs.map(l => ({ lang: l, v: table[l.s] }));
      scoped = true;
      if (sort === "startup") sort = "index";
    }
    state.scope = scope.value;
    render();
    sync();
  }
  scope.addEventListener("change", rescope);
  filter.addEventListener("input", () => { state.q = filter.value.trim(); render(); sync(); });
  filter.addEventListener("keydown", e => {
    if (e.key !== "Escape" || !filter.value) return;
    filter.value = "";
    filter.dispatchEvent(new Event("input"));
  });
  LI.selector($("board-select"));
  $("board-tools").append(share("board-panel"), tool("data", "Download data", () => {
    if (!listed.length) return null;
    const cols = ["place", "language", "version", "index", "speed_score", "memory_score", "code_score", "ms_per_run", "peak_mb", "tokens_per_program"];
    LI.csv(named(scoped ? "leaderboard-" + scope.value.slice(2).toLowerCase().replace(/[^a-z0-9]+/g, "-") : "leaderboard") + ".csv",
      scoped ? cols : [...cols, "startup_ms"],
      listed.map(({ lang, v }, i) => [i + 1, lang.n, lang.v, ...v.slice(0, 4).map(x => +x.toFixed(2)), v[4], +(v[5] / 1024).toFixed(3), v[6], ...(scoped ? [] : [v[7]])]));
    return "Data saved";
  }));
  render();
  if ([...scope.options].some(o => o.value === state.scope) && state.scope) { scope.value = state.scope; rescope(); }

  // Head to head ----------------------------------------------------------------
  (() => {
    const cost = (label, raw, text, word) => ({ label, text, score: l => against(raw(l), raw(base)),
      say: (w, l) => raw(l) / raw(w) < 1.005 ? "Level" : `${w.n} is ${fmt.times(raw(l) / raw(w))} ${word}` });
    const lines = [
      { label: "CLI index", text: l => fmt.score(l.x[0]), score: l => l.x[0],
        say: (w, l) => w.x[0] - l.x[0] < 0.05 ? "Level" : `${w.n} leads by ${(w.x[0] - l.x[0]).toFixed(1)}` },
      cost("Speed", l => l.m[0], l => fmt.ms(l.m[0]), "faster"),
      cost("Memory", l => l.m[2], l => fmt.mem(l.m[2]), "smaller"),
      cost("Code size", l => l.m[3], l => fmt.tok(l.m[3]) + " tokens", "shorter"),
      cost("Startup", l => l.st, l => fmt.ms(l.st), "quicker to start"),
    ];
    const sides = $("versus-pick");
    const left = LI.picker(sides, langs, state.a, l => choose("a", "b", l));
    sides.append(el("div", { class: "vs" }, el("span", { text: "vs." }), tool("swap", "Swap sides", () => { [state.a, state.b] = [state.b, state.a]; paint(); })));
    const right = LI.picker(sides, langs, state.b, l => choose("b", "a", l));
    // Picking the language already on the other side swaps the two, so there are always two to compare.
    function choose(side, other, lang) {
      if (lang === state[other]) state[other] = state[side];
      state[side] = lang;
      paint();
    }
    function paint() {
      const { a, b } = state;
      left.show(a); right.show(b);
      // Each bar takes its language's colour. The same colour twice falls back to ink and grey.
      const same = (a.c || "") === (b.c || "");
      const shade = l => same ? (l === a ? "var(--ink)" : "var(--neutral)") : l.c || "var(--neutral)";
      let wins = 0, losses = 0;
      $("versus-rows").replaceChildren(...lines.map(line => {
        const sa = line.score(a), sb = line.score(b), level = Math.abs(sa - sb) < 1e-9;
        const [w, l] = sa >= sb ? [a, b] : [b, a];
        const verdict = level ? "Level" : line.say(w, l);
        if (verdict !== "Level") sa > sb ? wins++ : losses++;
        const bar = (lang, s, cls) => el("span", { class: "bar " + cls }, el("i", { style: `width:${s.toFixed(1)}%;background:${shade(lang)}` }));
        const won = lang => verdict !== "Level" && lang === w ? " won" : "";
        return el("div", { class: "row" },
          el("b", { class: "num a" + won(a), text: line.text(a) }), bar(a, sa, "l"),
          el("span", { class: "k" }, line.label, el("small", { text: verdict })),
          bar(b, sb, "r"), el("b", { class: "num b" + won(b), text: line.text(b) }));
      }));
      $("versus-note").textContent = wins === losses ? `${a.n} and ${b.n} are ahead on ${wins} each.`
        : `${(wins > losses ? a : b).n} is ahead on ${Math.max(wins, losses)} of ${lines.length}.`;
      $("versus-more").href = `${root}compare/?a=${a.s}&b=${b.s}`;
      sync();
    }
    $("versus-tools").append(share("versus-panel"));
    paint();
  })();

  // Pareto frontier ---------------------------------------------------------------
  (() => {
    const axes = [
      { key: "index", label: "Index", long: "CLI index", up: true, get: l => l.x[0], text: v => fmt.score(v) },
      { key: "speed", label: "Speed", long: "Time per run (ms, log scale)", log: true, get: l => l.m[0], text: v => fmt.ms(v) },
      { key: "memory", label: "Memory", long: "Peak memory (MB, log scale)", log: true, get: l => l.m[2] / 1024, text: v => fmt.mem(v * 1024) },
      { key: "code", label: "Code size", long: "Tokens of source per program", get: l => l.m[3], text: v => fmt.tok(v) + " tokens" },
      { key: "startup", label: "Startup", long: "Startup (ms, log scale)", log: true, get: l => l.st, text: v => fmt.ms(v) },
    ];
    const axis = key => axes.find(a => a.key === key);
    const three = ["speed", "memory", "code"].map(axis);
    const tidy = v => Number(v.toPrecision(3)).toLocaleString("en-US");
    const W = 1000, H = 460, pad = { l: 60, r: 26, t: 30, b: 46 };
    let scene = null;

    // Round numbers along an axis: 1, 2 and 5 in each decade on a log axis, and only the decades when those crowd.
    function ticks(lo, hi, log) {
      const out = [];
      if (log) {
        for (let k = Math.floor(lo); k <= Math.ceil(hi); k++) for (const m of [1, 2, 5]) {
          const v = m * 10 ** k, p = Math.log10(v);
          if (p >= lo && p <= hi) out.push({ p, v, main: m === 1 });
        }
        const main = out.filter(t => t.main);
        return out.length > 8 && main.length > 1 ? main : out;
      }
      const raw = (hi - lo) / 6, unit = 10 ** Math.floor(Math.log10(raw));
      const step = [1, 2, 5, 10].map(m => m * unit).find(s => s >= raw);
      for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push({ p: v, v });
      return out;
    }

    function plan(list) {
      const ax = axis(state.x), ay = axis(state.y);
      const ruler = (a, from, to) => {
        const at = v => a.log ? Math.log10(v) : v;
        const vs = list.map(l => at(a.get(l))), min = Math.min(...vs), max = Math.max(...vs);
        const edge = (max - min || 1) * 0.07, lo = min - edge, hi = max + edge;
        const pos = p => from + (p - lo) / (hi - lo) * (to - from);
        return { lo, hi, pos, of: v => pos(at(v)) };
      };
      const sx = ruler(ax, pad.l, W - pad.r), sy = ruler(ay, H - pad.b, pad.t);
      const lines = [], texts = [];
      for (const t of ticks(sy.lo, sy.hi, ay.log)) {
        lines.push([pad.l, sy.pos(t.p), W - pad.r, sy.pos(t.p)]);
        texts.push({ x: pad.l - 8, y: sy.pos(t.p) + 4, text: tidy(t.v), anchor: "end" });
      }
      for (const t of ticks(sx.lo, sx.hi, ax.log)) {
        lines.push([sx.pos(t.p), pad.t, sx.pos(t.p), H - pad.b]);
        texts.push({ x: sx.pos(t.p), y: H - pad.b + 18, text: tidy(t.v), anchor: "middle" });
      }
      texts.push({ x: W - pad.r, y: H - 6, text: ax.long, anchor: "end" }, { x: pad.l, y: 14, text: ay.long, anchor: "start" });

      // A language is on the frontier when no other is at least as good on every measure and better on one.
      const overall = state.front === "all", dims = overall ? three : [ax, ay];
      const gain = (d, p, q) => d.up ? d.get(p) - d.get(q) : d.get(q) - d.get(p);
      const front = new Set(list.filter(p => !list.some(q => q !== p && dims.every(d => gain(d, q, p) >= 0) && dims.some(d => gain(d, q, p) > 0))));
      const points = list.map(l => ({ l, x: sx.of(ax.get(l)), y: sy.of(ay.get(l)), front: front.has(l), ring: overall && front.has(l), dim: overall && !front.has(l) }))
        .sort((a, b) => a.front - b.front);
      const line = overall ? null : points.filter(p => p.front).sort((a, b) => a.x - b.x).map(p => [p.x, p.y]);

      // Names go where they cover no logo and no other name. Frontier names are always written.
      const every = look.names === "all";
      const want = look.names === "none" ? [] : points.filter(p => every || p.front || p.l === base)
        .sort((a, b) => (b.front - a.front) || a.l.r - b.l.r);
      const taken = (every ? points : want).map(p => [p.x - 10, p.y - 10, p.x + 10, p.y + 10]);
      const labels = [];
      for (const p of want) {
        const w = p.l.n.length * 6.4 + 4;
        const spots = [[12, -4, "start"], [12, 14, "start"], [-12, -4, "end"], [-12, 14, "end"], [0, -14, "middle"], [0, 24, "middle"]].map(([dx, dy, anchor]) => {
          const x = p.x + dx, y = p.y + dy, left = anchor === "start" ? x : anchor === "end" ? x - w : x - w / 2;
          return { x, y, anchor, box: [left, y - 10, left + w, y + 3] };
        }).filter(s => s.box[0] >= pad.l - 40 && s.box[2] <= W - 2 && s.box[1] >= 0 && s.box[3] <= H - pad.b);
        const free = spots.find(s => !taken.some(b => s.box[0] < b[2] && s.box[2] > b[0] && s.box[1] < b[3] && s.box[3] > b[1]));
        const spot = free || (!every && (p.front || p.l === base) ? spots[0] : null);
        if (!spot) continue;
        taken.push(spot.box);
        labels.push({ x: spot.x, y: spot.y, text: p.l.n, anchor: spot.anchor });
      }
      return { W, H, lines, texts, line, points, labels, ax, ay, count: front.size };
    }

    const title = () => `${axis(state.y).label} against ${axis(state.x).label.toLowerCase()}`;
    const note = () => {
      const { ax, ay, count } = scene;
      const where = `${ay.up ? "Up" : "Down"} and ${ax.up ? "right" : "left"} is better.`;
      if (count === 1) return `${where} ${scene.points.find(p => p.front).l.n} alone is unbeaten on ${state.front === "all" ? "speed, memory and code size together" : "both"}.`;
      return state.front === "all"
        ? `${where} Ringed: the ${count} languages nothing else beats on speed, memory and code size together.`
        : `${where} The line joins the ${count} languages nothing else beats on both.`;
    };
    const ns = "http://www.w3.org/2000/svg";
    const s = (tag, attrs, text) => { const e = document.createElementNS(ns, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };

    function paint() {
      const list = picked.list().filter(l => [state.x, state.y].every(k => axis(k).get(l) > 0));
      if (!list.length) {
        scene = null;
        $("frontier-title").textContent = title();
        $("frontier-note").textContent = "";
        $("frontier").replaceChildren(el("p", { class: "blank" }, "No languages are selected. ",
          el("button", { class: "linkish", type: "button", text: "Show all", onclick: () => picked.set(() => true) })));
        return;
      }
      scene = plan(list);
      const { ax, ay } = scene;
      $("frontier-title").textContent = title();
      $("frontier-note").textContent = note();
      const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${ay.long} against ${ax.long}, one point per language` });
      for (const [x1, y1, x2, y2] of scene.lines) svg.append(s("line", { class: "grid", x1, y1, x2, y2 }));
      for (const t of scene.texts) svg.append(s("text", { x: t.x, y: t.y, "text-anchor": t.anchor }, t.text));
      if (scene.line && scene.line.length > 1) svg.append(s("polyline", { class: "front", points: scene.line.map(p => p.join(",")).join(" ") }));
      const tip = el("div", { class: "tip", hidden: true });
      for (const p of scene.points) {
        const l = p.l, words = `${l.n} · ${ay.text(ay.get(l))} · ${ax.text(ax.get(l))}`;
        const a = s("a", { href: root + "languages/" + l.s + "/", "aria-label": words, class: p.ring ? "ring" : p.dim ? "dim" : "" });
        a.append(s("rect", { x: p.x - 9, y: p.y - 9, width: 18, height: 18, rx: 4, fill: "#fff" }),
          s("image", { href: root + "logos/" + l.g, x: p.x - 8, y: p.y - 8, width: 16, height: 16 }));
        const show = () => {
          tip.hidden = false;
          tip.textContent = words;
          const box = svg.getBoundingClientRect();
          tip.style.left = p.x / W * box.width + "px";
          tip.style.top = p.y / H * box.height + "px";
        };
        a.addEventListener("mouseenter", show);
        a.addEventListener("focus", show);
        a.addEventListener("mouseleave", () => { tip.hidden = true; });
        a.addEventListener("blur", () => { tip.hidden = true; });
        svg.append(a);
      }
      for (const t of scene.labels) svg.append(s("text", { class: "lab", x: t.x, y: t.y, "text-anchor": t.anchor }, t.text));
      $("frontier").replaceChildren(svg, tip);
    }

    // Choosing the measure the other axis already shows swaps the two axes.
    const selects = { y: $("axis-y"), x: $("axis-x") };
    for (const [side, select] of Object.entries(selects)) {
      axes.forEach(a => select.append(new Option(a.label, a.key)));
      select.value = state[side];
      select.addEventListener("change", () => {
        const other = side === "x" ? "y" : "x";
        if (select.value === state[other]) { state[other] = state[side]; selects[other].value = state[other]; }
        state[side] = select.value;
        paint(); sync();
      });
    }
    tabs($("front-mode"), [{ key: "two", label: "This chart" }, { key: "all", label: "Overall" }], state.front, m => { state.front = m.key; paint(); sync(); });
    LI.selector($("frontier-select"));
    $("frontier-tools").append(
      settings(() => {
        const seg = el("div", { class: "seg", role: "tablist", "aria-label": "Names" });
        tabs(seg, [{ key: "frontier", label: "Frontier" }, { key: "all", label: "All" }, { key: "none", label: "None" }], look.names, m => { look.names = m.key; keepLook(); paint(); });
        return [el("div", { class: "opt" }, el("span", { text: "Names" }), seg)];
      }),
      share("frontier-panel"),
      saving("image", "Download image", async () => {
        if (!scene) return null;
        LI.download(named(`${state.y}-against-${state.x}`) + ".png", await Shot.plot({ title: title(), note: note(), foot, scene }));
        return "Image saved";
      }),
      tool("data", "Download data", () => {
        if (!scene) return null;
        const { ax, ay } = scene;
        LI.csv(named(`${state.y}-against-${state.x}`) + ".csv", ["language", ay.key, ax.key, "on_frontier"],
          scene.points.slice().sort((a, b) => a.l.r - b.l.r).map(p => [p.l.n, +ay.get(p.l).toFixed(3), +ax.get(p.l).toFixed(3), p.front ? "yes" : "no"]));
        return "Data saved";
      }));
    picked.watch(paint);
    paint();
  })();

  picked.watch(() => { draw(); render(); sync(); });
  draw();

  // Not measured ----------------------------------------------------------------
  const groups = new Map();
  for (const e of excluded) groups.set(e.group, [...(groups.get(e.group) || []), e]);
  $("excluded").replaceChildren(...[...groups].flatMap(([group, items]) => [
    el("h3", { text: group[0].toUpperCase() + group.slice(1) + " · " + items.length }),
    el("ul", { class: "reasons" }, items.map(e => el("li", {}, el("a", { href: e.url, rel: "noopener", text: e.name }), el("span", { text: e.reason })))),
  ]));
})();
