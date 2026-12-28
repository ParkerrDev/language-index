"use strict";

(() => {
  const { el, fmt, measures, chart, tabs, picker, load, root } = LI;
  const { programs, families } = LI.data;
  const langs = LI.data.langs.map(l => ({ ...l, r: l.overall.rank })).sort((a, b) => a.r - b.r);
  const $ = id => document.getElementById(id);
  const query = new URLSearchParams(location.search);
  let program = programs.find(p => p.id === query.get("p")) || programs[0];
  let lang = langs.find(l => l.s === query.get("l")) || langs.find(l => l.n === "C");
  const execution = [
    { key: "index", label: "Execution", note: "Time, CPU and peak memory count equally. Higher is better.",
      score: v => v[0], text: v => v[0].toFixed(2) },
    ...["Time", "CPU", "Memory"].map((label, i) => ({
      key: label, label, note: i === 2 ? "Peak memory in KiB. Taller bars use less memory." : "Time in milliseconds. Taller bars are faster.",
      score: (v, c) => LI.against(v[i + 1], c[i + 1]),
      text: v => i === 2 ? fmt.tok(v[3]) : v[i + 1].toFixed(3),
    })),
  ];
  let measure;

  const links = new Map();
  $("program-list").replaceChildren(...Object.entries(families).flatMap(([family, ids]) => [
    el("h3", { text: family }),
    ...ids.map(id => {
      const p = programs.find(x => x.id === id);
      const a = el("a", { href: "?p=" + id, text: p.title, title: p.does });
      a.addEventListener("click", e => { e.preventDefault(); program = p; draw(); });
      links.set(id, a);
      return a;
    }),
  ]));

  const choose = picker($("program-lang"), langs, lang, l => { lang = l; draw(); }, true);

  async function newProgram(selected, language) {
    const rows = (await load("overall.json")).hosts.workstation;
    if (selected !== program || language !== lang) return;
    const value = l => [rows[l.n].programScores[selected.id], ...rows[l.n].runs[selected.id]];
    chart($("program-chart"), langs.map(l => ({ lang: l, v: value(l) })), measure, {
      pick: l => { lang = l; choose.show(l); draw(); },
    });
    const source = await load("code/changes/" + language.s + ".json");
    if (selected !== program || language !== lang) return;
    const [points, wall, cpu, peak] = value(language);
    $("program-code-note").textContent = language.n + " · " + points.toFixed(2) + " points · " +
      wall.toFixed(3) + " ms · " + cpu.toFixed(3) + " ms CPU · " + fmt.tok(peak) + " KiB peak. Source file before the edits.";
    $("program-code").replaceChildren(LI.code(language, source.file, source.text, [
      el("a", { class: "btn", href: root + "sources/changes/" + language.s + ".zip", download: true, text: "All revisions" }),
      el("a", { class: "btn", href: root + "languages/" + language.s + "/#overall", text: "Results" }),
    ]));
  }

  async function draw() {
    const options = program.fresh ? execution : measures;
    if (!options.includes(measure)) {
      measure = options[0];
      tabs($("program-measure"), options, "index", m => { measure = m; draw(); });
    }
    history.replaceState(null, "", `?p=${program.id}&l=${lang.s}`);
    for (const [id, a] of links) a.toggleAttribute("aria-current", id === program.id);
    $("program-title").textContent = program.title;
    $("program-does").textContent = (program.does ? program.does + " " : "") + measure.note;
    if (program.fresh) return newProgram(program, lang);
    const mine = [program, lang];
    const scopes = await load("scopes.json");
    if (mine[0] !== program) return;
    const table = scopes.tasks[program.id];
    chart($("program-chart"), langs.map(l => ({ lang: l, v: table[l.s] })), measure, { pick: l => { lang = l; choose.show(l); draw(); } });
    const codes = await load("program/" + program.id + ".json");
    if (mine[0] !== program || mine[1] !== lang) return;
    const v = table[lang.s];
    const place = langs.map(l => table[l.s][0]).filter(x => x > v[0]).length + 1;
    $("program-code-note").textContent = `${lang.n} is #${place} of ${langs.length} on this program: ${fmt.ms(v[4])}, ${fmt.mem(v[5])}, ${fmt.tok(v[6])} tokens.`;
    $("program-code").replaceChildren(LI.code(lang, program.title, codes[lang.s], [
      el("a", { class: "btn", href: `${root}compare/?a=${lang.s}&p=${program.id}`, text: "Compare" }),
      el("a", { class: "btn", href: `${root}languages/${lang.s}/?p=${program.id}`, text: lang.n + " page" }),
    ]));
  }
  choose.show(lang);
  draw();
  const current = links.get(program.id);
  if (current && query.get("p")) current.scrollIntoView({ block: "center" });
})();
