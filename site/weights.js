"use strict";

// Sliders use tenths of a percentage point of the full index. Each category
// keeps its published budget, including when a single test takes all of it.
LI.weights = (() => {
  const { agentic: study, categories } = LI.data;
  const { groups, weights, hosts, primary } = study;
  const names = Object.keys(groups);
  const total = keys => keys.reduce((n, k) => n + weights[k], 0);
  const defaults = group => groups[group].map(k => weights[k] * 10);
  const budget = group => total(groups[group]) * 10;
  const saved = new Map();
  let lastEdit;
  const values = group => saved.get(group) || defaults(group);
  const changed = group => group ? saved.has(group) : saved.size > 0;
  const title = group => categories[group];
  const label = key => study.labels[key];
  const field = primary === "all" ? study.aggregate : hosts[primary];
  const cost = (row, key, i) => {
    const partial = row.partial?.includes(key === "build" ? "project" : key);
    return partial && i ? null : row[key]?.[i];
  };

  function set(group, parts) {
    if (parts && parts.some((v, i) => v !== weights[groups[group][i]] * 10)) saved.set(group, parts);
    else saved.delete(group);
  }

  function restore(query) {
    for (const group of names) {
      const raw = query.get("w_" + group.toLowerCase());
      if (!raw || !/^\d{1,4}(,\d{1,4})*$/.test(raw)) continue;
      const parts = raw.split(",").map(Number);
      if (parts.length === groups[group].length && parts.reduce((a, b) => a + b) === budget(group)) set(group, parts);
    }
  }

  function write(put) {
    for (const [group, parts] of saved) put("w_" + group.toLowerCase(), parts.join(","));
  }

  function adjust(group, index, amount) {
    if (lastEdit?.group !== group || lastEdit.index !== index) {
      lastEdit = { group, index, start: values(group) };
    }
    const { start } = lastEdit;
    const max = budget(group);
    const base = start[index] === max ? defaults(group) : start;
    const scale = (max - amount) / (max - base[index]);
    // Round cumulative shares so a drag never creates or loses weight.
    let used = 0;
    set(group, base.map((v, i) => {
      if (i === index) return amount;
      const before = used;
      used += v;
      return Math.round(used * scale) - Math.round(before * scale);
    }));
  }

  function observation(row, key) {
    const value = row.parts[key];
    const unknown = value == null ? 1 : row.partial.includes(key) ? 2 / 3 : 0;
    return { score: value ?? 50, unknown };
  }

  function test(name, key) {
    if (primary !== "all") return observation(field[name], key);
    const samples = Object.values(hosts).map(host => observation(host[name], key));
    return {
      score: samples.reduce((sum, p) => sum + p.score, 0) / samples.length,
      unknown: samples.reduce((sum, p) => sum + p.unknown, 0) / samples.length,
    };
  }

  function category(row, group) {
    if (!changed(group)) return row.groups[group];
    const shares = values(group);
    let low = 0, missing = 0;
    groups[group].forEach((k, i) => {
      const { score, unknown } = observation(row, k);
      missing += shares[i] * unknown;
      low += shares[i] * (score - 50 * unknown);
    });
    low /= budget(group);
    const gap = 100 * missing / budget(group);
    return { low, score: low + gap / 2, high: low + gap, coverage: 100 - gap };
  }

  function preview(row, group) {
    if (group) return category(row, group);
    const terms = names.map(g => ({ share: total(groups[g]) / 100, v: category(row, g) }));
    const balance = key => 100 - Math.sqrt(terms.reduce((sum, t) => sum + t.share * (100 - t.v[key]) ** 2, 0));
    return { low: balance("low"), score: balance("score"), high: balance("high"),
      coverage: terms.reduce((sum, t) => sum + t.share * t.v.coverage, 0) };
  }

  function result(name, group) {
    if (!changed(group)) return group ? field[name].groups[group] : field[name];
    if (primary !== "all") return preview(field[name], group);
    const rows = Object.values(hosts).map(host => preview(host[name], group));
    return Object.fromEntries(Object.keys(rows[0]).map(k => [k, rows.reduce((sum, r) => sum + r[k], 0) / rows.length]));
  }

  return { title, label, field, total, cost, test, result, restore, write, adjust, values, changed,
    reset(group) {
      lastEdit = null;
      if (group) saved.delete(group);
      else saved.clear();
    } };
})();

LI.weightEditor = (group, onChange, inspect) => {
  const { el, weights: model, data: { agentic: study } } = LI;
  const keys = study.groups[group], title = model.title(group);
  const total = model.total(keys);
  const descriptions = {
    project: "One release build plus one run of every CLI program. Interpreters skip the build.",
    clean: "Build in an empty folder and check the invoice against its expected answer.",
    pair: "Build two revisions at once. Use the slower time, total CPU and higher memory peak.",
    feedback: "Average the clean build, rebuild after an edit and two simultaneous edits. Each includes a test.",
    speed: "Elapsed time and CPU time count equally. We score each CLI program against C, then average by family.",
    memory: "Compare peak memory with C for each CLI program, then average by family.",
    startup: "Launch a process, answer one input and exit. Program timings also include startup.",
    fresh: "Each new program counts equally. We measure elapsed time, CPU time and peak memory.",
    runtime: "Each application counts equally. We measure elapsed time, CPU time and peak memory.",
    kernels: "Compare token counts for each CLI program with C, then average by program family.",
    source: "Count the complete CLI source, including the driver that runs the programs.",
    application: "Count the source for the larger applications.",
    defect: "Reject an undefined name. Half the credit is for naming it and half for locating the line.",
    safety: "Half the credit is for rejecting malformed inputs and half for catching an invalid index.",
    diagnostics: "Reject a typo and a call with the wrong argument count. Locating the errors earns half the points.",
    strictness: "Flag an unused binding and a discarded expression. Each counts equally.",
    repeatability: "How often does rebuilding the same source produce an identical binary?",
    proof: "Prove the audio rounding function correct and find a counterexample for a faulty version.",
  };
  const rules = {
    Development: "Elapsed time, CPU time and peak memory count equally. Each cost earns half credit when it matches C.",
    Execution: "Each cost is scored against C on the same system. Matching C earns half credit.",
    Checks: "A failed check earns zero. Missing results get half credit. These tests cover specific defects.",
    Source: "We compare each token count with C and average the scores across all three tokenizers.",
  };
  const reset = el("button", { type: "button", text: "Reset", "aria-label": "Reset " + title + " weights",
    onclick: () => { model.reset(group); explain(null); onChange(group); } });
  const id = (inspect ? "main-" : "compact-") + group.toLowerCase() + "-rule";
  const detail = el("p", { class: "weight-detail", id });
  const heading = el("span");
  let selected = null;
  function explain(index) {
    selected = index;
    items.forEach(({ button }, i) => button.setAttribute("aria-pressed", String(i === index)));
    const share = model.values(group)[index];
    detail.textContent = index == null ? rules[group] : descriptions[keys[index]];
    if (index == null) return;
    const shareText = +(share * 10 / total).toFixed(1) + "% of " + title;
    if (!inspect || !language.value) {
      detail.append(" " + shareText + ".");
      return;
    }
    const { score, unknown } = model.test(language.value, keys[index]);
    const note = unknown === 1 ? "Unmeasured, half credit" : unknown ? "Partly measured" : "";
    const points = score.toFixed(2) + " × " + shareText;
    detail.append(el("strong", { text: [note, points].filter(Boolean).join(" · ") }));
  }
  const items = keys.map((key, index) => {
    const name = model.label(key);
    const button = el("button", { type: "button", class: "weight-label", text: name, "aria-controls": id, title: "How this test works",
      onclick: () => explain(selected === index ? null : index) });
    const input = el("input", { type: "range", min: 0, max: total * 10, step: 1,
      "aria-describedby": id, "aria-label": title + " weight for " + name });
    const output = el("span", { class: "share" });
    const earned = inspect ? el("span", { class: "earned" }) : null;
    input.addEventListener("focus", () => explain(index));
    input.addEventListener("input", () => {
      model.adjust(group, index, +input.value);
      selected = index;
      onChange(group);
    });
    return { button, input, output, earned, row: el("div", { class: "weight-row" }, button, input, output, earned) };
  });
  const language = el("select", { "aria-label": "Show points for" });
  const score = el("b", { "aria-live": "polite" });
  function populate() {
    const langs = LI.picked.list().sort((a, b) => a.n.localeCompare(b.n));
    language.replaceChildren(...langs.map(l => new Option(l.n, l.n)));
    language.value = langs.some(l => l.n === inspect.name) ? inspect.name : inspect.first() || "";
    language.disabled = !langs.length;
    if (language.value) inspect.name = language.value;
  }
  language.addEventListener("change", () => {
    inspect.select(language.value);
    refresh();
  });
  function refresh() {
    const custom = model.changed(group);
    reset.disabled = !custom;
    heading.textContent = (custom ? "Custom weights" : "Test weights") + " · " + total + "% overall";
    const row = model.field[language.value];
    score.textContent = row ? model.result(language.value, group).score.toFixed(2) : "";
    if (inspect) inspect.mark();
    const values = model.values(group);
    items.forEach(({ input, output, earned }, i) => {
      input.value = values[i];
      const pct = values[i] / 10 + "%";
      output.textContent = pct;
      input.setAttribute("aria-valuetext", pct + " overall, " + +(values[i] * 10 / total).toFixed(1) + "% of " + title);
      if (earned) {
        const part = row && model.test(language.value, keys[i]);
        const unknown = !!part?.unknown;
        earned.textContent = part ? (part.score * values[i] / (10 * total)).toFixed(2) : "";
        earned.classList.toggle("unknown", unknown && values[i] > 0);
        earned.title = unknown ? "Includes half credit for missing results" : "Points toward the category score";
      }
      input.style.setProperty("--progress", values[i] * 10 / total + "%");
    });
    explain(selected);
  }
  if (inspect) populate();
  refresh();
  const node = el("section", { class: "weights", "aria-label": title + " weights" },
    el("div", { class: "weights-head" }, heading, reset),
    inspect && el("div", { class: "weight-row columns" }, "Test", el("span", { text: "Weight" }), "Points"),
    items.map(item => item.row),
    inspect && el("div", { class: "example" }, language, el("span", { text: title + " score" }), score),
    detail, inspect && el("a", { href: "method/#weights", text: "Scoring method" }));
  return { node, refresh, filter() { populate(); refresh(); } };
};
