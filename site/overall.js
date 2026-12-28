"use strict";

(() => {
  const { data, el, logo, fmt, tabs, matches, csv } = LI;
  const study = data.agentic;
  const $ = id => document.getElementById(id);
  const table = $("overall-table"), search = $("overall-search"), device = $("overall-device");
  const metric = $("device-metric"), single = $("device-single");
  const fmtScore = x => x.toFixed(2);
  const percent = x => Number(x.toFixed(1)) + "%";
  const views = [
    { key: "overall", label: "Overall" }, { key: "shared", label: "Shared tests" },
    { key: "build", label: "Build costs" }, { key: "checks", label: "Checks" },
    { key: "devices", label: "Devices" },
  ];
  const query = new URLSearchParams(location.search);
  let view = views.find(v => v.key === query.get("view"))?.key || "overall";
  let sort = 0, reverse = false, visible = [];
  const combined = Object.keys(study.aggregate).length;
  const pending = Object.entries(study.devices).filter(([k]) => !study.hosts[k]).map(([, name]) => name);
  const total = Object.keys(study.devices).length;
  const title = key => study.labels[key] + " · " + study.weights[key] + "%";
  const sharedWeight = study.common.reduce((n, key) => n + study.weights[key], 0);
  const notes = {
    overall: "Ranks use midpoints. Overlapping ranges mean missing tests could change the order.",
    shared: "Only the tests shared across the field, rescaled from " + sharedWeight + "% of the overall score. Each column shows points. Higher is better.",
    build: "Clean includes the first check. Pair shows the slower worker’s commands. Cores estimates CPU use over the full pair interval.",
    checks: "The broken edit uses an undefined name. Error time measures one rejection. Other checks show points. N/A means no result.",
    devices: "Each score uses that device’s C reference. The average requires a native result on every machine.",
  };
  const column = (label, get, format = fmtScore, low = false) => ({ label, get, format, low });
  const range = column("Range", r => r.low, (v, r) => v === r.high ? fmtScore(v) : fmtScore(v) + " to " + fmtScore(r.high));
  const group = key => {
    const get = r => r.groups[key];
    return column(key, r => get(r).coverage ? get(r).score : null, (v, r) => {
      const g = get(r);
      return g.coverage === 100 ? fmtScore(v) : g.low.toFixed(1) + " to " + g.high.toFixed(1);
    });
  };
  const component = k => column(title(k), r => r.parts[k]);
  const cost = (text, key, i) => ({ ...column(text, r => r.partial?.includes(key) && i ? null : r[key]?.[i],
    i === 2 ? x => (x / 1024).toFixed(1) + " MiB" : fmt.ms, true), unit: i === 2 ? "KiB" : "ms" });
  const metrics = {
    score: column("Overall score", r => r.score), common: column("Shared tests", r => r.common),
    build: cost("CLI suite build", "build", 0), clean: cost("Clean and check", "clean", 0),
    pair: cost("Simultaneous builds", "pair", 0), cpu: cost("Simultaneous CPU", "pair", 1),
    cores: { ...column("Pair cores", r => r.pairCores, fmtScore, true), unit: "cores" },
    memory: cost("Simultaneous peak", "pair", 2), edit: cost("Application edit", "edit", 0),
    execution: column("New programs (points)", r => r.parts.fresh),
    cli: column("CLI execution (points)", r => r.parts.cli),
  };
  const measured = name => Object.values(study.hosts).filter(h => h[name]).length;
  function deviceColumns() {
    const selected = metrics[metric.value];
    const project = (label, entries) => ({ ...selected, label, get: r => {
      const record = entries?.[r.name];
      return record ? selected.get(record) : null;
    } });
    return [...(selected.unit ? [] : [project("Average", study.aggregate)]),
      ...Object.entries(study.devices).map(([key, name]) => project(name, study.hosts[key])),
      column("Devices", r => measured(r.name), x => x + " / " + total)];
  }
  function columns() {
    switch (view) {
      case "shared": return [column("Shared", r => r.common), ...study.common.map(component)];
      case "checks": return [column("Checks measured", r => r.groups.Checks.coverage, percent),
        component("defect"), ...(device.value === "all" ? [] : [
          { ...column("Error time", r => r.probe.rejected ? r.probe.cost[0] : null, fmt.ms, true), unit: "ms" }]),
        ...study.groups.Checks.filter(k => k !== "defect").map(component)];
      case "build": return [cost("Clean", "clean", 0), cost("CPU", "clean", 1),
        cost("Peak", "clean", 2), cost("Pair", "pair", 0), cost("Pair CPU", "pair", 1),
        cost("Pair peak", "pair", 2), metrics.cores, cost("App edit", "edit", 0),
        cost("Suite build", "build", 0),
        { ...column("Pair elapsed", r => r.pairElapsed, fmt.ms, true), unit: "ms" }];
      case "devices": return deviceColumns();
      default: return [column("Score", r => r.score), range, column("Coverage", r => r.coverage, percent),
        ...Object.keys(study.groups).map(group), column("Possible rank", r => r.possibleRank[0],
          (v, r) => v === r.possibleRank[1] ? "#" + v : "#" + v + " to #" + r.possibleRank[1], true)];
    }
  }

  function valueCell(row, col, i) {
    const v = col.get(row);
    if (v == null) return el("td", {}, el("span", { class: "unset", text: "N/A", title: "No measurement" }));
    const display = col.format(v, row);
    if (i || view !== "overall") return el("td", { text: display });
    const style = "--lo:" + row.low + "%;--hi:" + row.high + "%;--mid:" + row.score + "%";
    return el("td", {}, el("span", { class: "interval", style }, el("b", { text: display }), el("i")));
  }

  function render(focus = false) {
    const byDevice = view === "devices";
    device.parentElement.hidden = byDevice;
    metric.parentElement.hidden = !byDevice;
    single.parentElement.hidden = !byDevice || Object.keys(study.hosts).length < 2;
    const all = device.value === "all" && !byDevice;
    const rows = all ? study.aggregate : study.hosts[byDevice ? "workstation" : device.value];
    const cols = columns();
    const active = cols[sort], asc = reverse !== active.low;
    const ordered = data.langs.filter(l => rows[l.n] && (single.parentElement.hidden || single.checked || measured(l.n) > 1))
      .map(l => ({ ...rows[l.n], lang: l, name: l.n }));
    const get = r => {
      const v = active.get(r);
      return v == null ? null : +v.toFixed(2);
    };
    ordered.sort((a, b) => {
      const x = get(a), y = get(b);
      if (x == null || y == null) return (x == null) - (y == null) || b.score - a.score;
      return (asc ? x - y : y - x) || a.name.localeCompare(b.name);
    });
    const headers = cols.map((col, i) => el("th", {
      scope: "col", "aria-sort": sort === i ? (asc ? "ascending" : "descending") : null,
    }, el("button", { type: "button", text: col.label, onclick: () => {
      reverse = i === sort && !reverse;
      sort = i;
      render(true);
    } })));
    table.tHead.replaceChildren(el("tr", {}, el("th", { scope: "col", text: "#" }),
      el("th", { scope: "col", text: "Language" }), headers));
    let previous, rank;
    for (const [i, row] of ordered.entries()) {
      if (get(row) !== previous) rank = i + 1;
      previous = get(row);
      row.place = previous == null ? "" : rank;
    }
    visible = ordered.filter(r => matches(r.lang, search.value));
    const body = table.tBodies[0];
    body.replaceChildren(...visible.map(r => el("tr", {}, el("td", { class: "rank", text: r.place }),
      el("td", {}, el("a", { class: "who", href: "languages/" + r.lang.s + "/" }, logo(r.lang), r.name)),
      cols.map((c, i) => valueCell(r, c, i)))));
    if (!visible.length) body.append(el("tr", {}, el("td", { colspan: cols.length + 2, text: "No matching languages" })));
    const machine = study.machines[device.value];
    $("overall-title").textContent = byDevice ? "Device comparison" :
      all ? "Equal device average" : study.devices[device.value] + " · " + machine.cpu + " · " + machine.arch;
    const full = ordered.filter(r => r.coverage === 100).length;
    const scope = view === "overall" ? full + " of " + ordered.length + " languages have complete coverage. " : "";
    $("overall-note").textContent = byDevice && metrics[metric.value].unit ?
      "Lower is better. These are raw readings. Compiler versions and operating systems also differ." : scope + notes[view];
    const status = pending.length ? pending.join(" and ") + " pending. No combined ranking yet." :
      combined + " languages measured on every device.";
    $("overall-status").textContent = visible.length + " of " + ordered.length + " languages. " + status;
    if (focus) headers[sort].firstChild.focus({ preventScroll: true });
  }

  function reset(keepSort = false) {
    if (device.value === "all" && view === "build") device.value = "workstation";
    device.querySelector('[value="all"]').disabled = !combined || view === "build";
    if (!keepSort) {
      sort = view === "devices" && !combined && !metrics[metric.value].unit ? 1 : 0;
      reverse = false;
      table.parentElement.scrollTo(0, 0);
    } else table.parentElement.scrollTop = 0;
    render();
    const addr = new URL(location.href);
    for (const [k, v] of [["view", view === "overall" ? "" : view],
      ["metric", view === "devices" && metric.value !== "score" ? metric.value : ""],
      ["single", view === "devices" && single.checked ? "1" : ""],
      ["device", device.value === (combined ? "all" : "workstation") ? "" : device.value], ["filter", search.value]]) {
      if (v) addr.searchParams.set(k, v);
      else addr.searchParams.delete(k);
    }
    history.replaceState(null, "", addr);
  }
  for (const [key, label] of Object.entries(study.devices)) {
    device.append(el("option", { value: key, text: label + (study.hosts[key] ? "" : " (pending)"), disabled: !study.hosts[key] }));
  }
  device.append(el("option", { value: "all", text: "All devices" + (combined ? "" : " (pending)") }));
  for (const [value, field] of Object.entries(metrics)) metric.append(el("option", { value, text: field.label }));
  if (Object.hasOwn(metrics, query.get("metric"))) metric.value = query.get("metric");
  single.checked = query.get("single") === "1";
  metric.addEventListener("change", () => reset());
  single.addEventListener("change", () => reset(true));
  const requested = query.get("device");
  device.value = Object.hasOwn(study.hosts, requested) ? requested : combined ? "all" : "workstation";
  search.value = query.get("filter") || "";
  tabs($("overall-view"), views, view, item => { view = item.key; reset(); });
  device.addEventListener("change", () => reset());
  search.addEventListener("input", () => reset(true));
  $("overall-csv").addEventListener("click", () => {
    const cols = columns().filter(c => c !== range && c.label !== "Possible rank");
    csv("overall-" + data.summary.edition + "-" + (view === "devices" ? view + "-" + metric.value : device.value + "-" + view) + ".csv",
      ["rank", "language", ...cols.map(c => c.unit ? c.label + " (" + c.unit + ")" : c.label),
        "overall_lower_bound", "overall_upper_bound", "best_possible_rank", "worst_possible_rank"],
      visible.map(r => [r.place, r.name, ...cols.map(c => c.get(r) ?? ""), byHost(r, "low"), byHost(r, "high"),
        ...(byHost(r, "possibleRank") || ["", ""])]));
  });
  function byHost(r, key) {
    return view === "devices" ? study.aggregate[r.name]?.[key] ?? "" : r[key];
  }
  reset();
})();
