"use strict";

(() => {
  const { el, fmt, against, measures, logo, chart, tabs, root, picked, tool, icon } = LI;
  const { langs, summary, excluded } = LI.data;
  const $ = id => document.getElementById(id);
  const base = langs.find(l => l.n === "C");
  const by = slug => langs.find(l => l.s === slug);
  const query = new URLSearchParams(location.search);
  const foot = `Edition ${summary.edition} · ${summary.date} · Agentic Language Index v${summary.studyVersion}`;
  const named = part => `language-index-${part}-edition-${summary.edition}`;

  // Run it locally: the panel opens in place, and the command follows the chosen mode.
  const runModes = [
    { key: "overall", label: "Overall", note: "This command tests C and Python with your installed tools. Choose a folder name that doesn't exist yet." },
    { key: "", label: "CLI timing", note: "Times the CLI programs in two sessions and prints a ranked table." },
    { key: " --check", label: "Check answers only", note: "Runs every program on fresh inputs and compares the answers. No timing." },
  ];
  const runCommand = $("run-command");
  const pickRun = mode => {
    const native = mode.key === "overall";
    $("native-note").hidden = !native;
    $("kit-note").hidden = native;
    runCommand.textContent = native ? "python3 overall.zip results C Python" : runCommand.dataset.base + mode.key;
    $("run-note").textContent = mode.note;
  };
  tabs($("run-mode"), runModes, runModes[0].key, pickRun);
  pickRun(runModes[0]);
  const showRun = open => {
    $("run").hidden = !open;
    $("run-open").setAttribute("aria-expanded", String(open));
  };
  $("run-open").addEventListener("click", () => showRun($("run").hidden));
  if (location.hash === "#run") showRun(true);

  // Startup is measured apart from Classic CLI and scored against C the same way.
  const startup = { key: "startup", label: "Startup", head: "Startup (ms)", title: "Startup",
    note: "Time to start, answer one input and exit, in ms. Startup is separate from the CLI score.",
    score: (v, c) => against(v[7], c[7]), text: v => fmt.msn(v[7]) };
  const wide = [...measures, startup];
  const all = langs.map(l => ({ lang: l, v: [...LI.values(l), l.st] }));
  const study = LI.data.agentic;
  const model = LI.weights;
  model.restore(query);
  const scores = [null, ...Object.keys(study.groups)].map(group => ({
    key: group ? group.toLowerCase() : "score", group, label: group ? model.title(group) : "Score", overall: true,
    title: group ? model.title(group) + " score" : "Overall score",
    score: v => v.score, text: v => fmt.score(v.score),
    note: "Missing tests get half credit.",
  }));

  // How things are drawn is the reader's own choice: it stays on this device and out of links.
  const look = { label: 12, values: true, ref: true, names: "frontier" };
  try { Object.assign(look, JSON.parse(localStorage.getItem("look") || "{}")); } catch {}
  const keepLook = () => { try { localStorage.setItem("look", JSON.stringify(look)); } catch {} };

  // What is shown is part of the address, so the address bar and every copied link reopen the same view.
  const axisKeys = ["index", "speed", "memory", "code", "startup", "build", "buildMemory", "cpu"];
  const state = {
    m: query.get("m"),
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
    for (const key of ["view", "filter", "detail", "s", "q", "order", "reverse"]) if (overall.has(key)) put(key, overall.get(key));
    if (state.m && state.m !== "score") put("m", state.m);
    model.write(put);
    if (inspect.name && measure?.overall) put("example", langs.find(l => l.n === inspect.name).s);
    if (picked.query()) parts.push(picked.query());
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

  // All small charts use the same language selection as the full ranking.
  function compactChart(box, m, source) {
    const reference = source.find(r => r.lang === base);
    const shown = chart(box, source.filter(r => picked.has(r.lang)), m, {
      limit: 10, base: reference.v, ceiling: m.overall || m.points ? 100 : null,
    });
    for (const link of box.querySelectorAll(".col")) link.setAttribute("aria-label", link.title);
    return shown;
  }

  const shortValue = new Intl.NumberFormat("en-US", { notation: "compact", maximumSignificantDigits: 3 });
  const cost = (key, label, unit, get) => ({
    key, label, unit, get, score: against,
    text: value => shortValue.format(value),
    describe: value => value.toLocaleString("en-US", { maximumSignificantDigits: 5 }) + " " + unit,
  });
  const buildCosts = [
    ["build", "Build"], ["project", "CLI build + tests"], ["clean", "Build + test"], ["pair", "Parallel builds"], ["edit", "After edit"],
  ].flatMap(([key, title]) => ["time", "CPU", "peak"].map((suffix, i) =>
    cost(key + i, title + " " + suffix, i === 2 ? "MiB" : "ms", (_, r) => {
      const value = model.cost(r, key, i);
      return value == null ? null : value / (i === 2 ? 1024 : 1);
    })));
  const runtimeCosts = [
    cost("wall", "Run time", "µs", l => l.m[0] * 1000),
    cost("cpu", "CPU time", "µs", l => l.m[1] * 1000),
    cost("rss", "Peak memory", "KiB", l => l.m[2]),
    cost("start", "Startup", "µs", l => l.st * 1000),
  ];
  const component = key => ({
    key, label: model.label(key), points: true, get: (_, r) => r.partial?.includes(key) ? null : r.parts[key],
    score: v => v, text: fmt.score, describe: v => fmt.score(v) + " points",
  });
  const panels = [["Development", buildCosts], ["Execution", runtimeCosts], ["Checks", []]];
  const selected = new Map(), panelViews = new Map();
  function metricPanel([group, costs]) {
    const category = scores.find(m => m.group === group), title = category.label;
    const options = [category, ...costs, ...study.groups[group].map(component)];
    const select = el("select", { "aria-label": title + " measure" });
    select.append(new Option("Score", category.key));
    for (const [label, entries] of [["Measurements", costs], ["Scores", options.filter(m => m.points)]]) {
      if (!entries.length) continue;
      const group = el("optgroup", { label });
      for (const m of entries) group.append(new Option(m.key === "startup" ? "Startup score" : m.label, m.key));
      select.append(group);
    }
    select.value = selected.get(group) || category.key;
    const box = el("div", { class: "scroller" });
    const note = el("p", { class: "sub", "aria-live": "polite" });
    function show() {
      const m = options.find(o => o.key === select.value);
      selected.set(group, m.key);
      if (m === category) {
        compactChart(box, m, chartRows(m));
        const complete = LI.picked.list().filter(l => model.result(l.n, group).coverage >= 99.999).length;
        note.textContent = (model.changed(group) ? "Custom · " : "") + complete + " of " + picked.count() + " fully measured";
        return;
      }
      const source = m.points ? model.field : study.hosts.workstation;
      const rows = langs.filter(l => source[l.n]).map(lang => ({ lang, v: m.get(lang, source[lang.n]) }))
        .filter(r => Number.isFinite(r.v));
      const measured = rows.filter(r => picked.has(r.lang));
      const detail = m.points ? "Points out of 100" : m.unit + " · Lower is better";
      note.textContent = detail + " · " + measured.length + " of " + picked.count() + " measured";
      if (!measured.length || !rows.some(r => r.lang === base)) {
        box.replaceChildren(el("p", { class: "blank", text: "No results for this selection." }));
        return;
      }
      const top = compactChart(box, m, rows);
      const ties = measured.filter(r => r.v === top[0].v).length;
      if (ties > 1) note.textContent += " · " + ties + " tied for first";
    }
    const editor = LI.weightEditor(group, weightsChanged);
    panelViews.set(group, switchToScore => {
      if (switchToScore) select.value = category.key;
      editor.refresh();
      show();
    });
    select.addEventListener("change", show);
    show();
    return el("div", { class: "panel category", id: category.key }, el("div", { class: "metric-head" },
      el("h2", { text: title }), select), note, box, editor.node);
  }

  function leaders(classic) {
    const top = chartRows(classic ? measures[0] : scores[0]).filter(r => picked.has(r.lang)).slice(0, 10);
    const list = $("leaders");
    list.closest("figure").hidden = !top.length;
    const category = classic ? "in Classic CLI" : model.changed() ? "with custom weights" : "overall";
    $("leaders-title").textContent = picked.count() === langs.length
      ? "Top " + top.length + " " + category : (classic ? "Classic CLI scores" : model.changed() ? "Custom scores" : "Overall scores");
    list.style.setProperty("--rows", Math.ceil(top.length / 2));
    list.replaceChildren(...top.map(({ lang, v }) => {
      const rank = classic ? lang.r : v.rank;
      const points = classic ? v[0] : v.score;
      const title = lang.n + " · " + points.toFixed(2) + " points" +
        (classic ? "" : " · " + +v.coverage.toFixed(1) + "% measured");
      return el("li", {}, el("a", {
        href: root + "languages/" + lang.s + "/" + (classic ? "#cli" : ""), title,
        "aria-label": "Rank " + rank + ", " + title,
      }, el("span", { class: "position", text: rank }), logo(lang),
      el("span", { class: "name", text: lang.n }),
      el("span", { class: "meter", style: `--c:${lang.c || "var(--neutral)"};--score:${points}%;--low:${classic ? points : v.low}%` }),
      el("b", { text: points.toFixed(2) })));
    }));
  }

  function highlights(classic) {
    leaders(classic);
    const cards = [
      [{ ...measures[1], text: v => shortValue.format(v[4] * 1000), describe: v => +(v[4] * 1000).toFixed(2) + " µs" },
        "Speed", "Microseconds per CLI run"],
      [{ ...measures[2], text: v => shortValue.format(v[5]), describe: v => fmt.tok(v[5]) + " KiB" },
        "Memory", "Peak KiB per CLI run"],
      [measures[3], "Code size", "Source tokens per CLI program"],
    ].map(([m, title, note]) => {
      const box = el("div", { class: "scroller" });
      compactChart(box, m, all);
      return el("div", { class: "panel" }, el("h2", { text: title }),
        el("p", { class: "sub", text: note }), box);
    });
    $("highlights").hidden = !picked.count();
    $("weight-guide").hidden = classic;
    panelViews.clear();
    $("benchmarks").replaceChildren(...cards, ...(classic ? [] : panels.map(metricPanel)));
  }

  // Every language ------------------------------------------------------------
  let measure, rows = [], shown = [], baseRow;
  let editor;
  const inspect = {
    name: langs.find(l => l.s === query.get("example"))?.n,
    first: () => rows.find(r => picked.has(r.lang))?.lang.n,
    select(name) { this.name = name; this.mark(); sync(); },
    mark() {
      $("chart").querySelector(".inspected")?.classList.remove("inspected");
      const index = shown.findIndex(r => r.lang.n === this.name);
      if (index >= 0) $("chart").querySelectorAll(".col")[index]?.classList.add("inspected");
    },
  };
  const custom = () => measure.overall && model.changed(measure.group);
  const chartTitle = () => measure.title + (custom() ? " · Custom" : "");
  const place = LI.rail($("chart"));
  const rank = (lang, i) => measure.key === "index" ? lang.r : measure.overall ? rows[i].v.rank : i + 1;
  const updatePicker = LI.selector($("chart-select"), () => rows.map(r => r.lang), rank);
  const chartNote = () => (measure.overall ? "Stripes show half credit for missing tests." : measure.note)
    + (look.ref ? " The dashed line marks C." : "");
  function legend() {
    const note = el("span", { text: measure.note, class: measure.overall ? "striped" : null });
    const ref = el("span", { class: "baseline", text: "C reference" });
    const reset = el("button", { type: "button", class: "linkish", text: "Reset all weights",
      onclick: () => { model.reset(); weightsChanged(); $("chart-measure").querySelector('[aria-selected=true]').focus(); } });
    reset.disabled = !model.changed();
    $("chart-note").replaceChildren(note, ...(look.ref ? [ref] : []), ...(measure.overall ? [reset] : []));
  }
  function draw() {
    $("chart-title").textContent = chartTitle();
    $("published-note").hidden = !measure.overall || !model.changed();
    legend();
    shown = chart($("chart"), rows.filter(r => picked.has(r.lang)), measure, { base: baseRow, look });
    if (measure.group) inspect.mark();
    updatePicker();
    place();
  }
  function chartRows(m) {
    if (!m.overall) return all;
    const ordered = langs.filter(l => model.field[l.n]).map(lang => ({
      lang, v: model.result(lang.n, m.group),
    })).sort((a, b) => b.v.score - a.v.score || a.lang.n.localeCompare(b.lang.n));
    let place = 0;
    return ordered.map(({ lang, v }, i) => {
      if (!i || v.score.toFixed(2) !== ordered[i - 1].v.score.toFixed(2)) place = i + 1;
      return { lang, v: { ...v, rank: v.rank ?? place } };
    });
  }
  function rankChart() {
    const source = chartRows(measure);
    baseRow = source.find(r => r.lang === base).v;
    rows = measure.overall ? source :
      source.slice().sort((a, b) => measure.score(b.v, baseRow) - measure.score(a.v, baseRow));
    draw();
  }
  function weightsChanged(group) {
    editor?.refresh();
    for (const [name, refresh] of panelViews) if (!group || group === name) refresh(!!group);
    leaders(false);
    const left = $("chart").scrollLeft;
    rankChart();
    $("chart").scrollLeft = left;
    if (!document.activeElement.matches(".weight-row input")) sync();
  }
  document.addEventListener("change", e => {
    if (e.target.matches(".weight-row input")) sync();
  });
  function chooseMeasure(m) {
    measure = m;
    state.m = m.key;
    rankChart();
    editor = m.group ? LI.weightEditor(m.group, weightsChanged, inspect) : null;
    $("weight-panel").hidden = !editor;
    $("weight-panel").replaceChildren(...(editor ? [editor.node] : []));
    place();
    sync();
  }
  // The table sets the index. Sorting its columns leaves the chart alone.
  LI.updateChart = classic => {
    if (measure && Boolean(measure.overall) === !classic) return;
    highlights(classic);
    const options = classic ? wide : scores;
    const active = options.find(m => m.key === state.m) || options[0];
    tabs($("chart-measure"), options, active.key, chooseMeasure);
    chooseMeasure(active);
  };
  // Display settings restyle the bars in place, so the chart keeps its scroll position.
  function restyle() {
    const cols = $("chart").querySelector(".cols");
    if (!cols) return;
    legend();
    cols.classList.toggle("novals", !look.values);
    cols.classList.toggle("noref", !look.ref);
    cols.style.setProperty("--label", look.label + "px");
  }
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
      LI.download(named(measure.key) + ".png", await Shot.bars({
        title: chartTitle(), note: chartNote(), foot,
        rows: shown, measure, look, ref: measure.score(baseRow, baseRow),
      }));
      return "Image saved";
    }),
    tool("data", "Download data", () => {
      if (!shown.length) return null;
      if (measure.overall) {
        const keys = custom() ? Object.keys(study.groups).flatMap(group => study.groups[group]) : [];
        const weights = custom() ? Object.keys(study.groups).flatMap(group => model.values(group).map(w => w / 10)) : [];
        LI.csv(named(measure.key + (custom() ? "-custom" : "")) + ".csv",
          ["index_version", "measure", "place", "language", "score", "lower_bound", "upper_bound", "measured_percent", ...keys.map(k => "weight_percent_" + k)],
          shown.map(({ lang, v }) => [study.version, measure.key, rank(lang, rows.findIndex(r => r.lang === lang)),
            lang.n, v.score, v.low, v.high, v.coverage, ...weights]));
      } else LI.csv(named(measure.key) + ".csv",
        ["place", "language", "version", "index", "speed_score", "memory_score", "code_score", "ms_per_run", "peak_mib", "tokens_per_program", "startup_ms"],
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
    const build = l => study.hosts.workstation[l.n];
    const milliseconds = v => v < 1 ? +(v * 1000).toFixed(2) + " µs" : fmt.ms(v);
    const axes = [
      { key: "index", label: "Index", long: "CLI index", up: true, get: l => l.x[0], text: fmt.score },
      { key: "speed", label: "Speed", long: "Run time (ms, log)", log: true, get: l => l.m[0], text: milliseconds },
      { key: "cpu", label: "CPU time", long: "CPU time (ms, log)", log: true, get: l => l.m[1], text: milliseconds },
      { key: "memory", label: "Memory", long: "Peak memory (MiB, log)", log: true, get: l => l.m[2] / 1024, text: v => v < 1 ? fmt.tok(v * 1024) + " KiB" : fmt.mbn(v * 1024) + " MiB" },
      { key: "code", label: "Code size", long: "Tokens per CLI program", get: l => l.m[3], text: v => fmt.tok(v) + " tokens" },
      { key: "startup", label: "Startup", long: "Startup (ms, log)", log: true, get: l => l.st, text: milliseconds },
      { key: "build", label: "Build time", long: "Build time (ms, log)", log: true, get: l => build(l).build?.[0], text: milliseconds },
      { key: "buildMemory", label: "Build memory", long: "Build peak (MiB, log)", log: true,
        get: l => model.cost(build(l), "build", 2) / 1024, text: v => v < 1 ? fmt.tok(v * 1024) + " KiB" : fmt.mbn(v * 1024) + " MiB" },
    ];
    const axis = key => axes.find(a => a.key === key);
    const three = ["speed", "memory", "code"].map(axis);
    const tidy = v => Number(v.toPrecision(3)).toLocaleString("en-US");
    const full = { W: 1000, H: 460, pad: { l: 60, r: 26, t: 30, b: 46 } };
    const small = { W: 340, H: 198, pad: { l: 42, r: 21, t: 26, b: 42 } };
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

    function plan(list, ax, ay, preview = false) {
      const { W, H, pad } = preview ? small : full;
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
      const overall = !preview && state.front === "all", dims = overall ? three : [ax, ay];
      const gain = (d, p, q) => d.up ? d.get(p) - d.get(q) : d.get(q) - d.get(p);
      const front = new Set(list.filter(p => !list.some(q => q !== p && dims.every(d => gain(d, q, p) >= 0) && dims.some(d => gain(d, q, p) > 0))));
      const points = list.map(l => ({ l, x: sx.of(ax.get(l)), y: sy.of(ay.get(l)), front: front.has(l), ring: overall && front.has(l), dim: overall && !front.has(l) }))
        .sort((a, b) => a.front - b.front);
      const line = overall ? null : points.filter(p => p.front).sort((a, b) => a.x - b.x).map(p => [p.x, p.y]);

      if (preview) return { W, H, lines, texts, line, points, ax, ay };

      // Skip crowded labels. The list below the plot always names every frontier entry.
      const every = look.names === "all";
      const want = look.names === "none" ? [] : points.filter(p => every || p.front || p.l === base)
        .sort((a, b) => (b.front - a.front) || a.l.r - b.l.r);
      const taken = points.map(p => [p.x - 10, p.y - 10, p.x + 10, p.y + 10]);
      const labels = [];
      for (const p of want) {
        const w = p.l.n.length * 6.4 + 4;
        const spots = [[12, -4, "start"], [12, 14, "start"], [-12, -4, "end"], [-12, 14, "end"], [0, -14, "middle"], [0, 24, "middle"]].map(([dx, dy, anchor]) => {
          const x = p.x + dx, y = p.y + dy, left = anchor === "start" ? x : anchor === "end" ? x - w : x - w / 2;
          return { x, y, anchor, box: [left, y - 10, left + w, y + 3] };
        }).filter(s => s.box[0] >= pad.l && s.box[2] <= W - 2 && s.box[1] >= pad.t && s.box[3] <= H - pad.b);
        const spot = spots.find(s => !taken.some(b => s.box[0] < b[2] && s.box[2] > b[0] && s.box[1] < b[3] && s.box[3] > b[1]));
        if (!spot) continue;
        taken.push(spot.box);
        labels.push({ x: spot.x, y: spot.y, text: p.l.n, anchor: spot.anchor });
      }
      return { W, H, lines, texts, line, points, labels, ax, ay, count: front.size };
    }

    const title = () => `${axis(state.y).label} against ${axis(state.x).label.toLowerCase()}`;
    const note = () => {
      const { ax, ay, count } = scene;
      const where = `${scene.points.length} measured. Better results are toward the ${ay.up ? "top" : "bottom"} ${ax.up ? "right" : "left"}.`;
      if (scene.points.length === 1) return where;
      if (count === 1) return `${where} ${scene.points.find(p => p.front).l.n} alone is unbeaten on ${state.front === "all" ? "speed, memory and code size together" : "both"}.`;
      return state.front === "all"
        ? `${where} Rings mark the ${count} languages no other entry beats on all three measures.`
        : `${where} The line joins the ${count} languages on the Pareto frontier.`;
    };
    const ns = "http://www.w3.org/2000/svg";
    const s = (tag, attrs, text) => { const e = document.createElementNS(ns, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };

    function plotFrame(layout) {
      const { W, H, ax, ay } = layout;
      const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${ay.long} against ${ax.long}, one point per language` });
      for (const [x1, y1, x2, y2] of layout.lines) svg.append(s("line", { class: "grid", x1, y1, x2, y2 }));
      for (const t of layout.texts) svg.append(s("text", { x: t.x, y: t.y, "text-anchor": t.anchor }, t.text));
      if (layout.line?.length > 1) svg.append(s("polyline", { class: "front", points: layout.line.map(p => p.join(",")).join(" ") }));
      return svg;
    }

    const pairs = [["speed", "memory"], ["speed", "code"], ["memory", "code"],
      ["speed", "startup"], ["speed", "build"], ["buildMemory", "build"]];
    const eligible = (x, y) => picked.list().filter(l => x.get(l) > 0 && y.get(l) > 0);
    function previews() {
      $("pareto").hidden = !picked.count();
      $("frontiers").replaceChildren(...pairs.map(([y, x]) => {
        const ax = axis(x), ay = axis(y);
        const title = ay.label + " vs " + ax.label.toLowerCase();
        const list = eligible(ax, ay);
        if (!list.length) return el("div", { class: "panel" }, el("h3", { text: title }),
          el("p", { class: "sub", text: "No paired results for this selection." }));
        const layout = plan(list, ax, ay, true);
        const svg = plotFrame(layout);
        const names = [];
        for (const p of layout.points) {
          const dot = s("circle", { cx: p.x, cy: p.y, r: p.front ? 5 : 3,
            fill: p.l.c || "var(--neutral)", class: p.front ? "unbeaten" : "peer" });
          dot.append(s("title", {}, [p.l.n, ay.text(ay.get(p.l)), ax.text(ax.get(p.l))].join(" · ")));
          svg.append(dot);
          if (p.front) names.push(p.l.n);
        }
        const open = () => {
          state.x = selects.x.value = x;
          state.y = selects.y.value = y;
          setMode("two");
          location.hash = "frontier-panel";
          $("frontier-panel").focus({ preventScroll: true });
        };
        const leaders = names.join(", ");
        return el("button", { class: "panel plot preview", type: "button", onclick: open,
          "aria-label": "Explore " + title + ". On the frontier, " + leaders },
          el("span", { class: "metric-head" }, title, el("span", { class: "expand", text: "Explore" })),
          el("span", { class: "sub", text: list.length + " measured · " + leaders, title: leaders }), svg);
      }));
    }

    function paint() {
      $("frontier-list").replaceChildren();
      const list = eligible(axis(state.x), axis(state.y));
      if (!list.length) {
        scene = null;
        $("frontier-title").textContent = title();
        $("frontier-note").textContent = picked.count() ? "No paired results for this selection." : "";
        $("frontier").replaceChildren(el("p", { class: "blank" }, picked.count() ? "" : "No languages are selected. ",
          el("button", { class: "linkish", type: "button", text: "Show all", onclick: () => picked.set(() => true) })));
        return;
      }
      scene = plan(list, axis(state.x), axis(state.y));
      const { W, H, ax, ay } = scene;
      $("frontier-title").textContent = title();
      $("frontier-note").textContent = note();
      const svg = plotFrame(scene);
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
          const plot = $("frontier");
          const half = tip.offsetWidth / 2;
          const x = Math.max(half, Math.min(plot.clientWidth - half, p.x / W * box.width - plot.scrollLeft));
          tip.style.left = x + plot.scrollLeft + "px";
          tip.style.top = Math.max(tip.offsetHeight + 12, p.y / H * box.height) + "px";
        };
        a.addEventListener("mouseenter", show);
        a.addEventListener("focus", show);
        a.addEventListener("mouseleave", () => { tip.hidden = true; });
        a.addEventListener("blur", () => { tip.hidden = true; });
        svg.append(a);
      }
      for (const t of scene.labels) svg.append(s("text", { class: "lab", x: t.x, y: t.y, "text-anchor": t.anchor }, t.text));
      $("frontier").replaceChildren(svg, tip);
      $("frontier").scrollLeft = 0;
      for (const { l, front } of scene.points) {
        if (!front) continue;
        const values = [ay, ax].map(a => a.text(a.get(l))).join(" · ");
        $("frontier-list").append(el("a", { href: root + "languages/" + l.s + "/" },
          logo(l), l.n, el("span", { text: values })));
      }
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
    function setMode(key) {
      state.front = key;
      const modes = [{ key: "two", label: "This chart" }, { key: "all", label: "All CLI measures" }];
      tabs($("front-mode"), modes, key, m => { state.front = m.key; paint(); sync(); });
      paint();
      sync();
    }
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
          scene.points.slice().sort((a, b) => a.l.r - b.l.r).map(p => [p.l.n, ay.get(p.l), ax.get(p.l), p.front ? "yes" : "no"]));
        return "Data saved";
      }));
    picked.watch(previews);
    previews();
    picked.watch(paint);
    setMode(state.front);
  })();

  picked.watch(() => { highlights(!measure.overall); editor?.filter(); draw(); sync(); });

  // Not measured ----------------------------------------------------------------
  const groups = new Map();
  for (const e of excluded) groups.set(e.group, [...(groups.get(e.group) || []), e]);
  $("excluded").replaceChildren(...[...groups].flatMap(([group, items]) => [
    el("h3", { text: group[0].toUpperCase() + group.slice(1) + " · " + items.length }),
    el("ul", { class: "reasons" }, items.map(e => el("li", {}, el("a", { href: e.url, rel: "noopener", text: e.name }), el("span", { text: e.reason })))),
  ]));
})();
