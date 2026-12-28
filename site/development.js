"use strict";

(() => {
  const { data, el, logo, tabs, root } = LI;
  const study = data.development;
  if (!study) return;
  const $ = id => document.getElementById(id);
  const lang = new Map(data.langs.map(l => [l.n, l]));
  const number = x => x.toLocaleString("en-US", { maximumFractionDigits: 2 });
  const points = x => x.toFixed(2);
  const ms = x => x < 1 ? number(1000 * x) + " µs" : x < 1000 ? number(x) + " ms" : number(x / 1000) + " s";
  const memory = x => x < 1024 ? number(x) + " KiB" : number(x / 1024) + " MiB";
  const text = x => String(x);
  const pct = x => number(x) + "%";
  const cell = (label, get, format = points, high = false) => ({ label, get, format, high });
  const hostIds = Object.keys(study.hosts);
  const total = Object.keys(study.labels).length;
  const select = $("host-select");
  const modes = [
    { key: "summary", label: "Overview" }, { key: "edit", label: "Edits" },
    { key: "run", label: "Runtime" }, { key: "evidence", label: "Evidence" },
  ];
  const notes = {
    summary: "Application trials contribute to the overall score. Source tokens use o200k.",
    edit: "Median time to a correct answer. The pair uses two isolated projects and ends when both changes pass.",
    run: "Median per application across fresh processes, including input, output and launch. Lower is better.",
    evidence: "Replays count exact answers. Error time averages two rejected edits. Compiled ports use build diagnostics and scripts use runtime diagnostics.",
  };
  let mode = "summary";

  function draw(table, rows, cols, index = 0, ascending = !cols[index].high, focus = false) {
    const sort = cols[index];
    const head = table.tHead;
    const ordered = [...rows].sort((a, b) => {
      const x = sort.get(a), y = sort.get(b);
      if (x == null || y == null) return (x == null) - (y == null) || a.name.localeCompare(b.name);
      const diff = typeof x === "number" ? x - y : String(x).localeCompare(String(y));
      return (ascending ? diff : -diff) || a.name.localeCompare(b.name);
    });
    const headers = cols.map((col, i) => el("th", {
      scope: "col", "aria-sort": i === index ? (ascending ? "ascending" : "descending") : null,
    }, el("button", { type: "button", text: col.label,
      onclick: () => draw(table, rows, cols, i, i === index ? !ascending : !col.high, true) })));
    head.replaceChildren(el("tr", {}, el("th", { scope: "col", text: "Language" }), headers));
    const body = table.tBodies[0];
    body.replaceChildren(...ordered.map(r => {
      const l = lang.get(r.name);
      const who = el("a", { class: "who", href: root + "languages/" + l.s + "/" }, logo(l), l.n);
      const line = el("tr", {}, el("td", {}, who));
      for (const c of cols) {
        const value = c.get(r);
        line.append(el("td", {}, value == null ? el("span", { class: "unset", text: "N/A" }) :
          c.format(value, r)));
      }
      return line;
    }));
    if (!ordered.length) body.append(el("tr", {}, el("td", { colspan: cols.length + 1, text: "No matches" })));
    if (focus) headers[index].firstChild.focus({ preventScroll: true });
  }

  const versions = cell("Toolchain", r => r.version, v => v.startsWith("sha256:") ? v.slice(7, 19) : v);
  const columns = {
    summary: [cell("Clean", r => r.clean?.[0], ms), cell("Edit", r => r.edit?.[0], ms), cell("Two edits", r => r.pair?.[0], ms),
      cell("Feedback points", r => r.parts?.feedback, points, true),
      cell("Runtime points", r => r.execution, points, true),
      cell("Source tokens", r => study.counts[r.name][0], number)],
    edit: [cell("Clean", r => r.clean?.[0], ms), cell("Clean CPU", r => r.clean?.[1], ms),
      cell("Clean peak", r => r.clean?.[2], memory), cell("Edit", r => r.edit?.[0], ms),
      cell("Edit CPU", r => r.edit?.[1], ms), cell("Edit peak", r => r.edit?.[2], memory),
      cell("Pair", r => r.pair?.[0], ms), cell("Pair CPU", r => r.pair?.[1], ms),
      cell("Pair peak", r => r.pair?.[2], memory)],
    evidence: [cell("Safety", r => r.parts?.safety, pct, true),
      cell("Strictness", r => r.parts?.strictness, pct, true),
      cell("Diagnostics", r => r.parts?.diagnostics, pct, true),
      cell("Error time", r => r.error_ms, ms),
      cell("Replays", r => r.matched, number, true),
      cell("Identical builds", r => r.parts?.repeatability, pct, true),
      cell("Proof", r => study.proofs[r.name]?.tool, text)],
  };
  function render() {
    const host = study.hosts[select.value];
    const view = mode;
    $("runtime-control").hidden = view !== "run";
    const metric = $("runtime-measure").selectedIndex;
    columns.run = ["catalogue", "audio", "events", "telemetry"].map(key =>
      cell(key[0].toUpperCase() + key.slice(1), r => r.runtime[key][metric],
        metric === 2 ? memory : ms)).concat(versions);
    const info = [host.machine.cpu, host.machine.system, host.machine.arch,
      host.finished.slice(0, 16).replace("T", " ") + " UTC"].join(" · ");
    $("host-info").textContent = info;
    $("work-note").textContent = notes[view];
    const rows = Object.entries(host.rows).map(([name, row]) => ({ name, ...row }));
    draw($("work-results"), rows, columns[view]);
    const coverage = hostIds.length + " of " + total + " machines measured.";
    const missing = Object.entries(host.missing).map(([n, why]) => n + " (" + why + ")");
    $("work-coverage").replaceChildren([coverage, ...missing].join(" ") + " ",
      el("a", { href: "../?device=" + select.value + "#overall", text: "See overall scores" }));
  }
  for (const id of hostIds) select.append(el("option", { value: id, text: study.labels[id] }));
  select.value = "workstation";
  select.addEventListener("change", render);
  $("runtime-measure").addEventListener("change", render);
  tabs($("work-view"), modes, mode, item => { mode = item.key; render(); });
  render();

  const filter = $("filter-builds");
  if (filter) {
    const builds = [cell("Est. total", r => r.estimatedPass?.[1], ms),
      cell("Est. tests", r => r.estimatedPass?.[0], ms),
      cell("Build time", r => r.build?.[0], ms), cell("Build CPU", r => r.overall.partial.length ? null : r.build?.[1], ms),
      cell("Peak RSS", r => r.overall.partial.length ? null : r.build?.[2], memory), cell("Version", r => r.v, text)];
    const show = () => draw($("build-results"), data.langs.filter(l =>
      l.n.toLowerCase().includes(filter.value.trim().toLowerCase())).map(l => ({ ...l, name: l.n })), builds);
    filter.addEventListener("input", show);
    show();
  }
})();
