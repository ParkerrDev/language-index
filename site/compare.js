"use strict";

(() => {
  const { el, fmt, logo, picker, load, tool } = LI;
  const { programs, families } = LI.data;
  const langs = LI.data.langs.map(l => ({ ...l, r: l.overall.rank })).sort((a, b) => a.r - b.r);
  const $ = id => document.getElementById(id);
  const query = new URLSearchParams(location.search);
  const by = slug => langs.find(l => l.s === slug);
  const c = langs.find(l => l.n === "C");
  const first = langs.find(l => l.overall.rank === 1);
  let a = by(query.get("a")) || first;
  let b = by(query.get("b")) || c;
  if (b === a) b = a === c ? langs.find(l => l !== c) : c;
  let program = programs.some(p => p.id === query.get("p")) ? query.get("p") : programs[0].id;

  const select = $("program");
  for (const f of families) {
    const group = el("optgroup", { label: f });
    programs.filter(p => p.family === f).forEach(p => group.append(new Option(p.title, p.id)));
    select.append(group);
  }
  select.value = program;

  const sides = $("pick");
  const left = picker(sides, langs, a, l => {
    if (l === b) { b = a; right.show(b); }
    a = l;
    draw();
  });
  sides.append(el("div", { class: "vs" }, el("span", { text: "vs." }),
    tool("swap", "Swap sides", () => { [a, b] = [b, a]; left.show(a); right.show(b); draw(); })));
  const right = picker(sides, langs, b, l => {
    if (l === a) { a = b; left.show(a); }
    b = l;
    draw();
  });

  function metric(label, text, score) {
    const va = score(a), vb = score(b), left = text(a), right = text(b);
    const cell = (value, won) => el("td", { class: won ? "best" : null },
      won && el("span", { class: "sr", text: "Winner, " }), value);
    return el("tr", {}, el("th", { scope: "row", text: label }), cell(left, left !== right && va > vb), cell(right, left !== right && vb > va));
  }

  const group = (name, ...rows) => el("tbody", {},
    el("tr", {}, el("th", { scope: "rowgroup", colspan: 3, text: name })), rows);
  const heading = lang => el("th", { scope: "col" },
    el("a", { href: "../languages/" + lang.s + "/" }, logo(lang), lang.n));
  const time = ms => ms < 1 ? Number((ms * 1000).toFixed(2)) + " µs" : Number(ms.toFixed(3)) + " ms";
  const range = ({ overall: r }) => r.low === r.high ? r.score.toFixed(2) : r.low.toFixed(2) + " to " + r.high.toFixed(2);

  async function draw() {
    history.replaceState(null, "", `?a=${a.s}&b=${b.s}&p=${program}`);
    $("duel").replaceChildren(
      el("thead", {}, el("tr", {}, el("th", { scope: "col", text: "Measure" }), heading(a), heading(b))),
      group("Overall",
        metric("Score", l => l.overall.score.toFixed(2),
          l => l.overall.low > (l === a ? b : a).overall.high ? 1 : 0),
        metric("Score range", range, () => 0),
        metric("Measured", l => Number(l.overall.coverage.toFixed(1)) + "%", () => 0)),
      group("Builds",
        metric("Clean build and test", l => fmt.ms(l.overall.clean[0]), l => -l.overall.clean[0]),
        metric("Parallel builds", l => fmt.ms(l.overall.pair[0]), l => -l.overall.pair[0]),
        metric("Parallel CPU time", l => l.overall.partial.length ? "N/A" : fmt.ms(l.overall.pair[1]),
          l => l.overall.partial.length ? NaN : -l.overall.pair[1]),
        metric("CLI build and test estimate", l => l.estimatedPass ? fmt.ms(l.estimatedPass[1]) : "N/A",
          l => l.estimatedPass ? -l.estimatedPass[1] : NaN)),
      group("Classic CLI",
        metric("CLI index", l => l.x[0].toFixed(2), l => l.x[0]),
        metric("Speed score", l => l.x[1].toFixed(2), l => l.x[1]),
        metric("Memory score", l => l.x[2].toFixed(2), l => l.x[2]),
        metric("Code size score", l => l.x[3].toFixed(2), l => l.x[3])),
      group("CLI measurements",
        metric("Run time", l => time(l.m[0]), l => -l.m[0]),
        metric("CPU time", l => time(l.m[1]), l => -l.m[1]),
        metric("Peak memory", l => fmt.mem(l.m[2]), l => -l.m[2]),
        metric("Source tokens", l => fmt.tok(l.m[3]), l => -l.m[3]),
        metric("Startup", l => time(l.st), l => -l.st)));
    const mine = [a, b, program];
    const scopes = await load("scopes.json");
    if (mine[0] !== a || mine[1] !== b) return;
    // Each bar takes its language's colour. Two greys, or the same colour twice, fall back to ink and grey.
    const same = (a.c || "") === (b.c || "");
    const shade = l => same ? (l === a ? "var(--ink)" : "var(--neutral)") : l.c || "var(--neutral)";
    const fill = (l, v) => el("i", { style: `background:${shade(l)};width:${v.toFixed(1)}%` });
    const key = l => el("span", { class: "key" }, el("i", { style: `background:${shade(l)}` }), l.n);
    $("duel-key").replaceChildren(key(a), key(b));
    $("duel-families").replaceChildren(...families.map(f => {
      const va = scopes.families[f][a.s][0], vb = scopes.families[f][b.s][0];
      return el("div", { class: "fam", title: `${f}: ${a.n} ${fmt.score(va)}, ${b.n} ${fmt.score(vb)}` },
        el("span", { text: f }), el("div", { class: "track" }, fill(a, va), fill(b, vb)),
        el("b", { text: fmt.score(va) + " · " + fmt.score(vb) }));
    }));
    const codes = await load("program/" + program + ".json");
    if (mine[0] !== a || mine[1] !== b || mine[2] !== program) return;
    const p = programs.find(x => x.id === program);
    const ta = scopes.tasks[program][a.s], tb = scopes.tasks[program][b.s];
    const line = (l, v) => `${l.n}: ${time(v[4])}, ${fmt.mem(v[5])}, ${fmt.tok(v[6])} tokens, score ${fmt.score(v[0])}`;
    $("code-note").textContent = (p.does ? p.does + " " : "") + line(a, ta) + ". " + line(b, tb) + ".";
    $("code-pair").replaceChildren(LI.code(a, p.title, codes[a.s]), LI.code(b, p.title, codes[b.s]));
  }

  select.addEventListener("change", () => { program = select.value; draw(); });
  left.show(a); right.show(b);
  draw();
})();
