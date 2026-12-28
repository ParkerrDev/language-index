"use strict";

(() => {
  const { el, fmt, against, logo, picker, load, tool } = LI;
  const { programs, families } = LI.data;
  const langs = LI.data.langs.map(l => ({ ...l, r: l.overall.rank })).sort((a, b) => a.r - b.r);
  const $ = id => document.getElementById(id);
  const query = new URLSearchParams(location.search);
  const by = slug => langs.find(l => l.s === slug);
  const c = langs.find(l => l.n === "C");
  const first = langs.find(l => l.overall.rank === 1);
  let a = by(query.get("a")) || first;
  let b = by(query.get("b")) || (a === c ? langs.find(l => l !== c) : c);
  let program = programs.some(p => p.id === query.get("p")) ? query.get("p") : programs[0].id;

  const select = $("program");
  for (const f of families) {
    const group = el("optgroup", { label: f });
    programs.filter(p => p.family === f).forEach(p => group.append(new Option(p.title, p.id)));
    select.append(group);
  }
  select.value = program;

  const sides = $("pick");
  const left = picker(sides, langs, a, l => { a = l; draw(); });
  sides.append(el("div", { class: "vs" }, el("span", { text: "vs." }),
    tool("swap", "Swap sides", () => { [a, b] = [b, a]; left.show(a); right.show(b); draw(); })));
  const right = picker(sides, langs, b, l => { b = l; draw(); });

  function tile(label, text, score) {
    const va = score(a), vb = score(b);
    const row = (l, mine, other) => el("div", { class: "row" + (mine > other ? " best" : "") },
      el("span", {}, logo(l), l.n), el("b", { text: text(l) }));
    return el("div", { class: "tile" }, el("div", { class: "k", text: label }), row(a, va, vb), row(b, vb, va));
  }

  async function draw() {
    history.replaceState(null, "", `?a=${a.s}&b=${b.s}&p=${program}`);
    $("duel").replaceChildren(
      tile("Overall", l => l.overall.score.toFixed(2),
        l => l.overall.low > (l === a ? b : a).overall.high ? 1 : 0),
      tile("Possible range", l => l.overall.low.toFixed(2) + " to " + l.overall.high.toFixed(2), () => 0),
      tile("Coverage", l => Number(l.overall.coverage.toFixed(1)) + "%", () => 0),
      tile("Clean build and check", l => fmt.ms(l.overall.clean[0]), l => -l.overall.clean[0]),
      tile("Simultaneous builds", l => fmt.ms(l.overall.pair[0]), l => -l.overall.pair[0]),
      tile("Simultaneous CPU", l => l.overall.partial.length ? "N/A" : fmt.ms(l.overall.pair[1]),
        l => l.overall.partial.length ? NaN : -l.overall.pair[1]),
      tile("CLI index", l => fmt.score(l.x[0]), l => l.x[0]),
      tile("Speed", l => fmt.ms(l.m[0]), l => l.x[1]),
      tile("Memory", l => fmt.mem(l.m[2]), l => l.x[2]),
      tile("Code size", l => fmt.tok(l.m[3]) + " tokens", l => l.x[3]),
      tile("Startup", l => fmt.ms(l.st), l => against(l.st, c.st)),
      tile("Est. build and test", l => l.estimatedPass ? fmt.ms(l.estimatedPass[1]) : "N/A",
        l => l.estimatedPass ? -l.estimatedPass[1] : NaN));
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
    const line = (l, v) => `${l.n}: ${fmt.ms(v[4])}, ${fmt.mem(v[5])}, ${fmt.tok(v[6])} tokens, score ${fmt.score(v[0])}`;
    $("code-note").textContent = (p.does ? p.does + " " : "") + line(a, ta) + ". " + line(b, tb) + ".";
    $("code-pair").replaceChildren(LI.code(a, p.title, codes[a.s]), LI.code(b, p.title, codes[b.s]));
  }

  select.addEventListener("change", () => { program = select.value; draw(); });
  left.show(a); right.show(b);
  draw();
})();
