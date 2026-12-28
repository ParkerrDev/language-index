"use strict";

(() => {
  const { data, el, logo, fmt, matches, csv, picked } = LI;
  const { agentic: study, summary } = data;
  const $ = id => document.getElementById(id);
  const table = $("overall-table"), search = $("overall-search"), device = $("overall-device");
  const selector = $("overall-view"), scope = $("scope");
  const metric = $("device-metric"), single = $("device-single");
  const query = new URLSearchParams(location.search);
  const combined = Object.keys(study.aggregate).length;
  const pending = Object.entries(study.devices).filter(([k]) => !study.hosts[k]).map(([, name]) => name);
  const total = Object.keys(study.devices).length;
  const measured = name => Object.values(study.hosts).filter(h => h[name]).length;
  const groups = Object.entries(study.groups);
  const weight = keys => keys.reduce((n, key) => n + study.weights[key], 0);
  const fmtScore = x => x.toFixed(2);
  const percent = x => Number(x.toFixed(1)) + "%";
  const time = x => x < 1 ? fmtScore(x * 1000) + " µs" : fmt.ms(x);
  const memory = x => x < 1024 ? fmt.tok(x) + " KiB" : (x / 1024).toFixed(1) + " MiB";
  const label = k => ({
    safety: "Safety checks", strictness: "Strictness", repeatability: "Identical builds",
    defect: "Broken edit", diagnostics: "Diagnostics", pair: "Parallel builds",
  }[k] || study.labels[k]);
  const views = {
    overall: ["Score breakdown", "Select a score to see how it adds up."],
    all: ["All measures", "Each test scores up to 100. Percentages show its weight. N/A means unmeasured."],
    build: ["Build and test", "Clean builds include a test. For paired builds we count the slower time, total CPU and higher peak memory."],
    runtime: ["Runtime and source", "Program scores combine time, CPU and memory. Source counts cover the complete CLI suite."],
    checks: ["Checks and proofs", "Every replay must match the expected output. N/A means unmeasured."],
    shared: ["Shared tests", "These tests account for " + weight(study.common) + "% of the score."],
    devices: ["Compare devices", "Each device uses its own C results as the baseline. Rank follows the selected device."],
    cli: ["Classic CLI", "Speed, peak memory and source tokens count equally. Startup is separate."],
  };
  const legacy = location.hash === "#board-panel" || location.hash === "#board";
  const classicPanels = ["#cli", "#frontier-panel", "#versus-panel"];
  const classicLink = classicPanels.includes(location.hash)
    || ["index", "speed", "memory", "code", "startup"].includes(query.get("m"));
  let view = Object.hasOwn(views, query.get("view")) ? query.get("view") :
    legacy || classicLink || query.has("s") || query.has("q") ? "cli" : "overall";
  let sort = Number(query.get("order")), reverse = query.get("reverse") === "1";
  let visible = [], scopes;
  let expanded = data.langs.find(l => l.s === query.get("detail"))?.n;
  const column = (label, get, format = fmtScore, low = false, unit = "") => ({ label, get, format, low, unit });
  const component = k => ({ ...column(label(k), r => r.parts[k]), hint: study.weights[k] + "%", key: k });
  const cost = (text, key, i) => column(text, r => r.partial?.includes(key) && i ? null : r[key]?.[i],
    i === 2 ? memory : time, true, i === 2 ? "KiB" : "ms");
  const score = column("Score", r => r.score);
  const range = column("Score range", r => r.low, (v, r) => v === r.high ? fmtScore(v) : fmtScore(v) + " to " + fmtScore(r.high));
  const ranks = column("Possible rank", r => r.possibleRank[0],
    (v, r) => v === r.possibleRank[1] ? "#" + v : "#" + v + " to #" + r.possibleRank[1], true);
  const coverage = column("Measured", r => r.coverage, percent);
  const contributions = groups.map(([name, keys]) => ({
    ...column(name, r => r.groups[name].score * weight(keys) / 100),
    hint: "/ " + weight(keys), group: name,
  }));
  const metrics = {
    score, common: column("Shared tests", r => r.common),
    build: cost("CLI suite build", "build", 0), clean: cost("Clean and check", "clean", 0),
    pair: cost("Simultaneous builds", "pair", 0), cpu: cost("Simultaneous CPU", "pair", 1),
    cores: column("Pair cores", r => r.pairCores, fmtScore, true, "cores"),
    memory: cost("Simultaneous peak", "pair", 2), edit: cost("Application edit", "edit", 0),
    execution: column("New programs (points)", r => r.parts.fresh),
    cli: column("CLI execution (points)", r => r.parts.cli),
  };

  function deviceColumns() {
    const selected = metrics[metric.value];
    return [...Object.entries(study.devices).map(([key, name]) => ({
      ...selected, label: name, get: r => {
        const record = study.hosts[key]?.[r.name];
        return record ? selected.get(record) : null;
      },
    })), column("Devices", r => measured(r.name), x => x + " / " + total)];
  }

  function cliColumns() {
    const field = (label, i, format, unit) => ({
      ...column(label, r => r.cli[i], format, i >= 4, unit), index: i,
    });
    return [field("CLI index", 0), field("Run time", 4, time, "ms"), field("Peak", 5, memory, "KiB"),
      field("Tokens", 6, fmt.tok), ...(!scope.value ? [field("Startup", 7, time, "ms")] : []),
      field("Speed points", 1), field("Memory points", 2), field("Source points", 3)];
  }

  function columns() {
    switch (view) {
      case "all": return [coverage, ...groups.flatMap(([, keys]) => keys.map(component)), range, ranks];
      case "shared": return [metrics.common, ...study.common.map(component)];
      case "checks": return [column("Coverage", r => r.groups.Checks.coverage, percent),
        ...study.groups.Checks.map(component), ...(device.value === "all" ? [] : [
          column("Error time", r => r.probe.rejected ? r.probe.cost[0] : null, time, true, "ms"),
          column("Output replays", r => data.replays[device.value]?.[r.name], fmt.tok)])];
      case "build": return [metrics.build, cost("Build CPU", "build", 1), cost("Build peak", "build", 2),
        cost("Build + tests", "project", 0), metrics.clean, cost("Clean CPU", "clean", 1),
        cost("Clean peak", "clean", 2), metrics.pair, metrics.cpu, metrics.memory, metrics.cores, metrics.edit,
        column("Pair elapsed", r => r.pairElapsed, time, true, "ms")];
      case "runtime": return [...study.groups.Execution.map(component), ...study.groups.Source.map(component),
        ...["o200k", "cl100k", "p50k"].map((name, i) => costTokens(name, i)),
        ...Object.keys(study.workloads).map(k => column(k.replaceAll("_", " "), r => r.runs[k][0], time, true, "ms"))];
      case "devices": return deviceColumns();
      case "cli": return cliColumns();
      default: return [coverage, ...contributions, range];
    }
  }
  function costTokens(name, i) {
    return column(name, r => r.tokens[i], fmt.tok, true);
  }

  function breakdown(row) {
    const panels = groups.map(([name, keys]) => {
      const g = row.groups[name], max = weight(keys);
      const earned = fmtScore(g.score * max / 100);
      const entries = keys.map(k => {
        const partial = row.partial?.includes(k);
        const value = row.parts[k];
        const maxPoints = study.weights[k];
        const points = value == null ? null : fmtScore(value * maxPoints / 100);
        return el("div", {}, el("dt", { text: label(k) }),
          el("dd", { class: points == null ? "unset" : null,
            text: points == null ? "N/A" : points + " / " + maxPoints + (partial ? "*" : "") }));
      });
      return el("section", {}, el("h3", { text: name + " · " + earned + " / " + max }), el("p", { class: "sub", text: percent(g.coverage) + " measured" }), el("dl", {}, entries));
    });
    const timing = device.value === "all" ? null : el("p", { class: "sub", text:
      "Clean build and test " + time(row.clean[0]) + " · Parallel builds " + time(row.pair[0]) +
      (row.edit ? " · Application edit " + time(row.edit[0]) : "") +
      " · Broken edit " + (row.probe.rejected ? "rejected" : "accepted") });
    const replays = data.replays[device.value]?.[row.name];
    const bounds = range.format(row.low, row) + " points · Possible rank " + ranks.format(row.possibleRank[0], row);
    const evidence = replays ? " All " + replays + " application replays matched." : "";
    const partial = row.partial?.length ? " * Build CPU and memory are unknown." : "";
    const unknown = device.value === "all" ? "N/A means at least one device lacks a result. Totals include results from the other devices. " :
      row.coverage < 100 ? "Missing measurements receive half credit. N/A means unmeasured. " : "";
    return el("tr", { class: "breakdown", id: "details-" + row.lang.s },
      el("td", { colspan: table.tHead.rows[0].cells.length }, el("div", { class: "details-body" },
        el("strong", { text: row.name + " · " + bounds }), timing, el("div", { class: "parts" }, panels),
        el("p", { class: "sub", text: unknown + "Rounding can affect the sum." + partial + evidence }),
        el("a", { href: "languages/" + row.lang.s + "/#overall", text: "Toolchain and measurements" }))));
  }

  function scoreCell(row) {
    const style = "--lo:" + row.low + "%;--hi:" + row.high + "%;--mid:" + row.score + "%";
    const button = el("button", { class: "interval", type: "button", style,
      "aria-label": row.name + " score breakdown, " + fmtScore(row.score) + " points, " + percent(row.coverage) + " measured",
      "aria-expanded": String(expanded === row.name),
      onclick: () => {
        const open = expanded !== row.name;
        table.querySelector(".breakdown")?.remove();
        table.querySelector('[aria-expanded="true"]')?.setAttribute("aria-expanded", "false");
        expanded = open ? row.name : null;
        updateAddress();
        button.setAttribute("aria-expanded", String(open));
        if (open) {
          const tr = button.closest("tr");
          tr.after(breakdown(row));
          const scroller = table.parentElement;
          const gap = tr.getBoundingClientRect().top - table.tHead.getBoundingClientRect().bottom;
          const needed = tr.offsetHeight + tr.nextElementSibling.offsetHeight;
          const available = scroller.clientHeight - table.tHead.offsetHeight;
          scroller.scrollTop += Math.min(gap, Math.max(0, gap + needed - available));
        }
      },
    }, el("b", { text: fmtScore(row.score) }), el("i"));
    return el("td", { class: "total" }, button);
  }

  function valueCell(row, col, baseline) {
    if (col === score) return scoreCell(row);
    const v = col.get(row);
    if (v == null) return el("td", {}, el("span", { class: "unset", text: "N/A", title: "No measurement" }));
    if (col.index != null) {
      const width = col.low ? LI.against(v, baseline[col.index]) : v;
      const color = row.lang.c || "var(--neutral)";
      return el("td", {}, el("span", { class: col.index === 0 ? "cell lead" : "cell",
        style: `--w:${width};--c:${color}` }, el("b", { text: col.format(v) }), el("i")));
    }
    const group = row.groups[col.group];
    const partial = group ? group.coverage < 100 : col.key && row.partial?.includes(col.key);
    const hint = partial ? (group ? percent(group.coverage) + " measured" : "Partial measurement") : null;
    return el("td", { title: hint }, col.format(v, row), partial && el("span", { class: "sr", text: " " + hint }));
  }

  function render(focus = false) {
    const byDevice = view === "devices", cli = view === "cli";
    $("index-mode").querySelector('[value="' + (cli ? "cli" : "overall") + '"]').checked = true;
    $("cli").hidden = !cli;
    $("board-title").textContent = cli ? "CLI leaderboard" : "Overall leaderboard";
    $("board-version").hidden = cli;
    $("board-method").href = cli ? "method/#cli" : "method/#overall";
    table.parentElement.setAttribute("aria-label", cli ? "CLI results" : "Overall results");
    $("chart-host").hidden = cli;
    $("chart-device").value = device.value;
    $("chart-device").querySelector('[value="all"]').disabled = device.querySelector('[value="all"]').disabled;
    LI.updateChart(device.value, cli);
    device.disabled = cli;
    metric.parentElement.hidden = !byDevice;
    scope.parentElement.hidden = !cli;
    $("board-select").hidden = !cli && picked.count() === data.langs.length;
    single.parentElement.hidden = !byDevice || Object.keys(study.hosts).length < 2;
    const all = device.value === "all";
    const rows = all ? study.aggregate : study.hosts[device.value];
    table.dataset.view = view;
    const cols = cli ? columns() : [score, ...columns()];
    const language = column("Language", r => r.name, String, true);
    if (sort !== -1 && (!Number.isInteger(sort) || !cols[sort])) { sort = 0; reverse = false; }
    const active = sort === -1 ? language : cols[sort], asc = reverse !== active.low;
    const subset = cli && scope.value ? scopes?.[scope.value.startsWith("f:") ? "families" : "tasks"][scope.value.slice(2)] : null;
    if (cli && scope.value && !subset) {
      table.tBodies[0].replaceChildren();
      $("overall-csv").disabled = true;
      $("overall-note").textContent = "Loading program results…";
      return;
    }
    const ordered = data.langs.filter(l => rows[l.n]).map(l => ({ ...rows[l.n], lang: l, name: l.n,
      cli: subset ? subset[l.s] : [...LI.values(l), l.st] }));
    const baseline = cli && ordered.find(r => r.name === "C").cli;
    if (cli) {
      ordered.sort((a, b) => b.cli[0] - a.cli[0] || a.lang.r - b.lang.r);
      ordered.forEach((r, i) => { r.cliRank = subset ? i + 1 : r.lang.r; });
    }
    ordered.sort((a, b) => {
      const x = active.get(a), y = active.get(b);
      if (active === language) return asc ? x.localeCompare(y) : y.localeCompare(x);
      if (x == null || y == null) return (x == null) - (y == null) || a.rank - b.rank;
      return (sort === 0 && !cli ? (asc ? b.rank - a.rank : a.rank - b.rank) : (asc ? x - y : y - x)) ||
        (cli ? a.cliRank - b.cliRank : a.rank - b.rank) || a.name.localeCompare(b.name);
    });
    const header = (col, i) => el("th", {
      scope: "col", "aria-sort": sort === i ? (asc ? "ascending" : "descending") : null,
    }, el("button", { type: "button", onclick: () => {
      reverse = i === sort && !reverse;
      sort = i;
      reset(true, true);
    } }, col.label, col.hint && el("small", { text: col.hint })));
    const headers = [header(language, -1), ...cols.map(header)];
    table.tHead.replaceChildren(el("tr", {}, el("th", { scope: "col", text: "#" }),
      headers));
    visible = ordered.filter(r => matches(r.lang, search.value) && picked.has(r.lang) &&
      (single.parentElement.hidden || single.checked || measured(r.name) > 1));
    if (cli || !visible.some(r => r.name === expanded)) expanded = null;
    const body = table.tBodies[0];
    body.replaceChildren(...visible.flatMap(r => {
      const version = device.value === "workstation" ? r.lang.v : r.version;
      const name = el("a", { class: "who", href: "languages/" + r.lang.s + "/", title: r.version },
        logo(r.lang), el("span", {}, r.name, version && el("small", { text: version })));
      const tr = el("tr", {}, el("td", { class: "rank", text: cli ? r.cliRank : r.rank }), el("td", {}, name), cols.map(c => valueCell(r, c, baseline)));
      return expanded === r.name ? [tr, breakdown(r)] : [tr];
    }));
    if (!visible.length) {
      const clear = el("button", { class: "linkish", type: "button", text: "Clear filters", onclick: () => {
        search.value = "";
        if (byDevice) single.checked = true;
        picked.set(() => true);
        reset(true);
        search.focus();
      } });
      body.append(el("tr", {}, el("td", { colspan: cols.length + 2 },
        el("div", { class: "details-body" }, "No matching languages. ", clear))));
    }
    const machine = study.machines[device.value];
    const full = ordered.filter(r => r.coverage === 100).length;
    const status = pending.length ? pending.join(" and ") + " pending." : combined + " measured on every device.";
    const info = all ? "Equal device average" : machine.cpu + " · " + machine.arch;
    $("overall-note").textContent = view === "overall" && full < ordered.length
      ? full + " of " + ordered.length + " languages have complete results. Missing tests receive half credit."
      : views[view][1];
    $("overall-status").textContent = (visible.length === ordered.length ? visible.length : visible.length + " of " + ordered.length) + " languages · " + info + " · " + status;
    $("overall-csv").disabled = !visible.length || (cli && !!scope.value && !scopes);
    if (focus) headers[sort + 1].firstChild.focus({ preventScroll: true });
  }

  function reset(keepSort = false, focus = false) {
    const raw = ["cli", "build", "runtime"].includes(view);
    device.querySelector('[value="all"]').disabled = !combined || raw;
    if (view === "cli" || (raw && device.value === "all")) device.value = "workstation";
    if (!keepSort) {
      sort = 0;
      reverse = false;
      expanded = null;
      table.parentElement.scrollLeft = 0;
    }
    table.parentElement.scrollTop = 0;
    render(focus);
    updateAddress();
  }

  function updateAddress() {
    const addr = new URL(location.href);
    if (view !== "cli" && classicPanels.includes(addr.hash)) addr.hash = "chart-panel";
    addr.searchParams.delete("q");
    for (const [k, v] of [["view", view === "overall" ? "" : view],
      ["metric", view === "devices" && metric.value !== "score" ? metric.value : ""],
      ["single", view === "devices" && single.checked ? "1" : ""],
      ["device", device.value === (combined ? "all" : "workstation") ? "" : device.value],
      ["filter", search.value], ["detail", visible.find(r => r.name === expanded)?.lang.s],
      ["order", sort], ["reverse", reverse ? "1" : ""], ["s", view === "cli" ? scope.value : ""]]) {
      if (v) addr.searchParams.set(k, v);
      else addr.searchParams.delete(k);
    }
    history.replaceState(null, "", addr);
  }

  async function selectScope(keepSort = false) {
    if (view === "cli" && scope.value && !scopes) {
      const requestedScope = scope.value;
      reset(keepSort);
      try { scopes = await LI.load("scopes.json"); }
      catch {
        if (view !== "cli" || scope.value !== requestedScope) return;
        scope.value = "";
        reset();
        $("overall-note").textContent = "Could not load individual programs. Showing the full suite.";
        return;
      }
      if (view !== "cli" || scope.value !== requestedScope) return;
    }
    reset(keepSort);
  }

  for (const [key, [title]] of Object.entries(views)) selector.append(new Option(title, key));
  selector.value = view;
  for (const [key, label] of Object.entries(study.devices)) {
    device.append(el("option", { value: key, text: label + (study.hosts[key] ? "" : " (pending)"), disabled: !study.hosts[key] }));
  }
  device.append(el("option", { value: "all", text: "All devices" + (combined ? "" : " (pending)") }));
  for (const [value, field] of Object.entries(metrics)) metric.append(new Option(field.label, value));
  if (Object.hasOwn(metrics, query.get("metric"))) metric.value = query.get("metric");
  single.checked = query.get("single") === "1";
  const requested = query.get("device");
  device.value = Object.hasOwn(study.hosts, requested) ? requested : combined ? "all" : "workstation";
  search.value = query.get("filter") || query.get("q") || "";
  scope.append(new Option("All " + summary.programs + " CLI programs", ""));
  const kinds = el("optgroup", { label: "Program families" });
  data.families.forEach(f => kinds.append(new Option(f, "f:" + f)));
  const tasks = el("optgroup", { label: "Individual programs" });
  data.programs.forEach(p => tasks.append(new Option(p.title, "t:" + p.id)));
  scope.append(kinds, tasks);
  if ([...scope.options].some(o => o.value === query.get("s"))) scope.value = query.get("s");
  LI.selector($("board-select"));
  picked.watch(() => reset(true));
  let lastDevice = device.value, lastView = view === "cli" ? "overall" : view;
  function changeView(next) {
    if (view !== "cli" && next === "cli") {
      lastDevice = device.value;
      lastView = view;
    } else if (view === "cli") {
      device.value = lastDevice;
    }
    view = selector.value = next;
    selectScope();
  }
  selector.addEventListener("change", () => changeView(selector.value));
  $("index-mode").addEventListener("change", e => changeView(e.target.value === "cli" ? "cli" : lastView));
  scope.addEventListener("change", () => selectScope());
  device.addEventListener("change", () => reset());
  $("chart-device").replaceChildren(...Array.from(device.options, opt => opt.cloneNode(true)));
  $("chart-device").addEventListener("change", e => {
    device.value = e.target.value;
    reset();
  });
  metric.addEventListener("change", () => reset());
  single.addEventListener("change", () => reset(true));
  search.addEventListener("input", () => reset(true));
  search.addEventListener("keydown", e => {
    if (e.key === "Escape" && search.value) {
      search.value = "";
      reset(true);
    }
  });
  $("board-tools").append(LI.tool("link", "Copy link", async () => {
    const url = new URL(location.href);
    url.hash = "overall";
    if (!await LI.copyText(url.href)) prompt("Copy this link", url.href);
    return "Link copied";
  }));
  $("overall-csv").addEventListener("click", () => {
    const cols = columns().filter(c => c !== range && c !== ranks && c !== coverage);
    const heading = c => {
      const label = view === "devices" && c.label !== "Devices" ? c.label + " " + metrics[metric.value].label : c.label;
      if (c.group) return label + " (points " + c.hint + ")";
      return label + (c.hint ? " (" + c.hint + ")" : c.unit ? " (" + c.unit + ")" : "");
    };
    const name = ["index-v" + study.version, "edition-" + summary.edition, device.value, view];
    if (view === "devices") name.push(metric.value);
    if (view === "cli" && scope.value) name.push(scope.value.replace(/[^a-z0-9]+/gi, "-"));
    if (view === "cli") {
      csv(name.join("-") + ".csv", ["edition", "cli_rank", "language", "toolchain", ...cols.map(heading)],
        visible.map(r => [summary.edition, r.cliRank, r.name, r.version, ...cols.map(c => c.get(r))]));
      return;
    }
    csv(name.join("-") + ".csv",
      ["index_version", "edition", "device", "overall_rank", "language", "toolchain", "overall_score", "coverage_percent",
        "overall_lower_bound", "overall_upper_bound", "best_possible_rank", "worst_possible_rank",
        ...cols.map(heading)],
      visible.map(r => [study.version, summary.edition, device.value, r.rank, r.name, r.version ?? "", r.score, r.coverage,
        r.low, r.high, ...r.possibleRank, ...cols.map(c => c.get(r) ?? "")]));
  });
  if (legacy) {
    history.replaceState(null, "", location.pathname + location.search + "#overall");
    $("overall").scrollIntoView();
  }
  selectScope(true).then(() => {
    const selected = table.querySelector('[aria-expanded="true"]');
    if (selected) table.parentElement.scrollTop = selected.closest("tr").offsetTop - table.tHead.offsetHeight;
  });
})();
