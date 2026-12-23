"use strict";

(() => {
  const { el, fmt, load, root } = LI;
  const { lang, info, tasks, families, programs, summary, c } = LI.data;
  const $ = id => document.getElementById(id);
  const tint = lang.c ? `;--c:${lang.c}` : "";

  // Headline numbers -------------------------------------------------------------
  const versus = (mine, base) => {
    const r = mine / base;
    return el("span", { class: r < 1 ? "up" : null, text: lang.n === "C" ? "the baseline" : fmt.times(r) + " C" });
  };
  const tile = (k, v, unit, ...d) => el("div", { class: "tile" }, el("div", { class: "k", text: k }),
    el("div", { class: "v" }, v, unit ? el("small", { text: unit }) : null), el("div", { class: "d" }, ...d));
  const range = lang.rr[0] === lang.rr[1] ? "holds with any one family left out" : `#${lang.rr[0]} to #${lang.rr[1]} with any one family left out`;
  const split = text => text.split(" ");
  const [t, tu] = split(fmt.ms(lang.m[0])), [m, mu] = split(fmt.mem(lang.m[2])), [st, su] = split(fmt.ms(lang.st));
  const interval = lang.vc ? ` (${lang.vc[1]} to ${lang.vc[2]})` : "";
  $("tiles").replaceChildren(
    tile("Agentic Language Index", fmt.score(lang.x[0]), "", el("b", { text: `#${lang.r} of ${summary.languages}` }), ", " + range),
    tile("Speed", t, tu, lang.vc ? el("span", { class: lang.vc[0] < 1 ? "up" : null, text: fmt.times(lang.vc[0]) + " C", title: "Median time ratio against C across program families, with its interval" }) : "the baseline", interval, " · score ", el("b", { text: fmt.score(lang.x[1]) })),
    tile("Memory", m, mu, versus(lang.m[2], c.m[2]), " · score ", el("b", { text: fmt.score(lang.x[2]) })),
    tile("Code size", fmt.tok(lang.m[3]), "tokens", versus(lang.m[3], c.m[3]), " · score ", el("b", { text: fmt.score(lang.x[3]) })),
    tile("Startup", st, su, versus(lang.st, c.st), " · not in the index"));

  // Families -----------------------------------------------------------------------
  $("families").replaceChildren(...Object.entries(families).map(([name, v]) =>
    el("div", { class: "fam", title: `${name}: speed ${fmt.score(v[1])}, memory ${fmt.score(v[2])}, code ${fmt.score(v[3])}` },
      el("span", { text: name }), el("div", { class: "track", style: `--w:${v[0].toFixed(1)}` + tint }, el("i")), el("b", { text: fmt.score(v[0]) }))));

  // Programs -------------------------------------------------------------------------
  const table = $("programs");
  table.tHead.replaceChildren(el("tr", {}, ...["", "Program", "Speed", "Memory", "Code size", "Index", "Rank"].map(h => el("th", { scope: "col", text: h }))));
  let open = null;
  const cell = (text, score, lead) => el("td", { class: lang.n !== "C" && score > 50 ? "win" : null },
    el("span", { class: "cell" + (lead ? " lead" : ""), style: `--w:${score.toFixed(1)}` + tint }, el("b", { text }), el("i")));

  async function toggle(tr, p) {
    const was = open;
    if (open) { open.next.remove(); open.tr.classList.remove("open"); open = null; }
    if (was && was.tr === tr) return;
    const holder = el("td", { colspan: 7 }, el("p", { class: "sub", text: "Loading the code" }));
    const next = el("tr", { class: "code-row" }, holder);
    tr.classList.add("open");
    tr.after(next);
    open = { tr, next };
    try {
      const code = await load("code/" + lang.s + ".json");
      holder.replaceChildren(LI.code(lang, p.title, code[p.id], [
        el("a", { class: "btn", href: `${root}compare/?a=${lang.s}&p=${p.id}`, text: "Compare" }),
        el("a", { class: "btn", href: `${root}programs/?p=${p.id}`, text: "All languages" }),
      ]));
    } catch {
      holder.replaceChildren(el("p", { class: "sub", text: "The code did not load. Check the connection and select the program again." }));
    }
  }

  function draw() {
    const q = $("pfilter").value.trim().toLowerCase();
    const rows = [];
    let family = null, n = 0;
    programs.forEach((p, i) => {
      if (q && !(p.title + " " + p.id + " " + p.family + " " + p.does).toLowerCase().includes(q)) return;
      if (p.family !== family) { family = p.family; rows.push(el("tr", { class: "group" }, el("td", { colspan: 7, text: family }))); }
      const v = tasks[p.id];
      const tr = el("tr", { tabindex: 0, "aria-expanded": "false" },
        el("td", { text: i + 1 }),
        el("td", {}, el("span", { class: "title", text: p.title }), el("span", { class: "does", text: p.does })),
        cell(fmt.ms(v[0]), v[4]), cell(fmt.mem(v[1]), v[5]), cell(fmt.tok(v[2]), v[6]), cell(fmt.score(v[3]), v[3], true),
        el("td", { class: "rank", text: "#" + v[7] }));
      const go = () => toggle(tr, p).then(() => tr.setAttribute("aria-expanded", String(open && open.tr === tr)));
      tr.addEventListener("click", () => { if (!getSelection().toString()) go(); });
      tr.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      rows.push(tr);
      n++;
    });
    open = null;
    table.tBodies[0].replaceChildren(...(n ? rows : [el("tr", { class: "group" }, el("td", { colspan: 7, text: "No program matches." }))]));
  }
  $("pfilter").addEventListener("input", draw);
  draw();
  const wanted = new URLSearchParams(location.search).get("p");
  if (wanted) {
    const at = programs.findIndex(p => p.id === wanted);
    const tr = at < 0 ? null : [...table.tBodies[0].rows].find(r => r.cells[0].textContent === String(at + 1));
    if (tr) { tr.click(); tr.scrollIntoView({ block: "center" }); }
  }

  // Build and run ------------------------------------------------------------------------
  const r = info.robust;
  const item = (k, ...v) => v.some(x => x) ? [el("dt", { text: k }), el("dd", {}, ...v)] : [];
  $("commands").replaceChildren(el("dl", { class: "kv" },
    ...item("Toolchain", info.version),
    ...item("Build", info.build && el("code", { text: info.build })),
    ...item("Run", info.run && el("code", { text: info.run.replace("{tools}/", "") })),
    ...item("Files", info.files.join(", ")),
    ...item("Revision", info.revision && el("span", { class: "hash", text: info.revision })),
    ...item("Rank if measured again", `#${r.session_1} in the first session, #${r.session_2} in the second.`),
    ...item("Rank without one measure", `#${r.omit_time} without speed, #${r.omit_memory} without memory, #${r.omit_source} without code size.`)));
})();
