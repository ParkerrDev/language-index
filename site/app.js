"use strict";

// Shared pieces for every page. Pages read their data from the inline JSON
// block, so the first paint needs no request.
const LI = (() => {
  const root = document.body.dataset.root || "";
  const node = document.getElementById("data");
  const data = node ? JSON.parse(node.textContent) : {};

  function el(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") e.className = v;
      else if (k === "text") e.textContent = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (k === "style") e.style.cssText = v;
      else e.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) e.append(kid);
    return e;
  }

  const msn = x => x < 10 ? x.toFixed(2) : x < 100 ? x.toFixed(1) : Math.round(x).toLocaleString("en-US");
  const mbn = kib => { const mb = kib / 1024; return mb < 1 ? mb.toFixed(2) : mb < 10 ? mb.toFixed(1) : Math.round(mb).toLocaleString("en-US"); };
  const fmt = {
    score: x => x.toFixed(1), msn, mbn,
    ms: x => msn(x) + " ms",
    mem: kib => kib < 1024 ? msn(kib) + " KiB" : mbn(kib) + " MiB",
    tok: n => Math.round(n).toLocaleString("en-US"),
    times: r => (r < 10 ? r.toFixed(2) : r < 100 ? r.toFixed(1) : Math.round(r).toLocaleString("en-US")) + "×",
  };
  // Every measure is scored the same way: C is 50, and half the cost of C is 66.7.
  const against = (value, base) => 100 * base / (base + value);

  // A row is [index, speed, memory, code scores, ms, KiB, tokens]. Charts and
  // columns order by the number they print, scored against C's number.
  const measures = [
    { key: "index", label: "Index", head: "Index", title: "CLI index", note: "Speed, memory and source tokens count equally.", score: v => v[0], text: v => fmt.score(v[0]) },
    { key: "speed", label: "Speed", head: "Speed (ms)", title: "Speed", note: "Milliseconds per run. Taller bars are faster.", score: (v, c) => against(v[4], c[4]), text: v => msn(v[4]) },
    { key: "memory", label: "Memory", head: "Memory (MiB)", title: "Memory", note: "Peak memory per run in MiB. Taller bars use less memory.", score: (v, c) => against(v[5], c[5]), text: v => mbn(v[5]) },
    { key: "code", label: "Code size", head: "Code (tokens)", title: "Code size", note: "Source tokens per program. Taller bars use fewer tokens.", score: (v, c) => against(v[6], c[6]), text: v => fmt.tok(v[6]) },
  ];
  const values = lang => [...lang.x, lang.m[0], lang.m[2], lang.m[3]];

  function logo(lang, cls) {
    return el("img", { class: "logo" + (cls ? " " + cls : ""), src: root + "logos/" + lang.g, alt: "", loading: "lazy", width: 20, height: 20 });
  }

  // v holds a CLI row or the selected overall score and its bounds.
  // opts.base is C's row, so the scores hold when C itself is not among the rows.
  function chart(box, rows, measure, opts = {}) {
    const c = opts.base ?? rows.find(r => r.lang.n === "C").v;
    const order = rows.map(r => ({ ...r, s: measure.score(r.v, c) })).sort((a, b) => b.s - a.s);
    const shown = opts.limit ? order.slice(0, opts.limit) : order;
    if (!shown.length) {
      box.replaceChildren(el("p", { class: "blank" }, "No languages are selected. ",
        el("button", { class: "linkish", type: "button", text: "Show all", onclick: () => picked.set(() => true) })));
      return [];
    }
    const ref = measure.score(c, c);
    const top = opts.ceiling || Math.max(ref, ...shown.map(r => r.s)) || 1;
    const look = opts.look || {};
    const cols = el("div", {
      class: "cols" + (!opts.limit && shown.length <= 24 ? " few" : "") + (look.values === false ? " novals" : "") + (look.ref === false ? " noref" : ""),
      style: `--ref:${(ref / top).toFixed(4)}` + (look.label ? `;--label:${look.label}px` : ""),
    }, el("div", { class: "ref" }));
    for (const { lang, v, s } of shown) {
      cols.append(el("a", {
        class: "col" + (lang.n === "C" && !measure.overall ? " base" : ""),
        href: root + "languages/" + lang.s + "/" + (measure.overall ? "#overall" : ""),
        style: `--h:${(100 * s / top).toFixed(2)}` + (lang.c ? `;--c:${lang.c}` : ""),
        title: measure.describe ? lang.n + " · " + measure.describe(v) : measure.overall ? `${lang.n} · ${s.toFixed(2)} points · ${+v.coverage.toFixed(1)}% measured`
          : `${lang.n}: ${measure.text(v)}` + (measure.key === "index" ? "" : ` (score ${fmt.score(s)})`),
        onclick: opts.pick ? e => { e.preventDefault(); opts.pick(lang); } : null,
      },
        el("span", { class: "stack" }, el("span", { class: "val", text: measure.text(v) }), el("span", {
          class: measure.overall ? "fill missing" : "fill", style: measure.overall ? `--missing:${100 * (s - v.low) / top}` : null,
        })),
        logo(lang), el("span", { class: "name" }, el("span", { text: lang.n }))));
    }
    box.replaceChildren(cols);
    box.scrollLeft = 0;
    return shown;
  }

  function tabs(box, items, current, pick) {
    box.onkeydown = event => {
      const index = [...box.children].indexOf(event.target);
      if (index < 0) return;
      const n = items.length;
      const next = { ArrowLeft: (index + n - 1) % n, ArrowRight: (index + 1) % n, Home: 0, End: n - 1 }[event.key];
      if (next == null) return;
      event.preventDefault();
      box.children[next].focus();
      box.children[next].click();
    };
    box.replaceChildren(...items.map(m => el("button", {
      type: "button", role: "tab", "aria-selected": String(m.key === current), text: m.label,
      tabindex: m.key === current ? "0" : "-1",
      onclick: event => {
        for (const b of box.children) {
          const active = b === event.currentTarget;
          b.tabIndex = active ? 0 : -1;
          b.setAttribute("aria-selected", String(active));
        }
        pick(m);
      },
    })));
  }

  // What people type for a language that is spelled another way.
  const alias = {
    "JavaScript": "js node ecmascript", "TypeScript": "ts", "Python": "py", "Go": "golang", "C++": "cpp cplusplus",
    "C#": "csharp cs dotnet", "F#": "fsharp", "Visual Basic (.NET)": "vb vbnet", "Objective-C": "objc",
    "Bash/Shell": "sh shell", "Common Lisp": "lisp cl", "Blood (bawk)": "awk", "Scheme": "chez", "Rust": "rs", "Ruby": "rb",
  };
  // A term of one or two letters must start a word, so "c" finds C and not every name with a c in it.
  function matches(lang, text) {
    const terms = text.toLowerCase().split(",").map(t => t.trim()).filter(Boolean);
    if (!terms.length) return true;
    const words = (lang.n + " " + (alias[lang.n] || "")).toLowerCase();
    return terms.some(t => t.length < 3 ? words.split(/[^a-z0-9+#]+/).some(w => w.startsWith(t)) : words.includes(t));
  }
  // Exact name first, then names that start with the text, then the rest in ranking order.
  function nearest(langs, text) {
    const q = text.trim().toLowerCase();
    const grade = l => l.n.toLowerCase() === q ? 0 : l.n.toLowerCase().startsWith(q) ? 1 : 2;
    return langs.filter(l => matches(l, q)).sort((a, b) => grade(a) - grade(b));
  }

  // One suggestion list, used as a search field and as a logo dropdown.
  function suggest(input, host, langs, choose, opts = {}) {
    let pop = null, at = 0, found = [];
    const close = () => { if (pop) pop.remove(); pop = null; input.setAttribute("aria-expanded", "false"); };
    function draw() {
      const q = input.value.trim().toLowerCase();
      found = nearest(langs(), q).slice(0, opts.max || 60);
      at = Math.min(at, Math.max(found.length - 1, 0));
      if (!pop) { pop = el("div", { class: opts.inline ? "list" : "pop", role: "listbox" }); host.append(pop); }
      input.setAttribute("aria-expanded", "true");
      pop.replaceChildren(...(found.length ? found.map((l, i) => el("div", {
        role: "option", "aria-selected": String(i === at),
        onmousedown: e => e.preventDefault(),
        onclick: () => { close(); choose(l); },
        onmousemove: () => { if (at !== i) { at = i; mark(); } },
      }, logo(l), l.n, el("small", { text: "#" + l.r }))) : [el("div", { class: "none", text: "No language matches" })]));
    }
    function mark() {
      [...pop.querySelectorAll("[role=option]")].forEach((o, i) => {
        o.setAttribute("aria-selected", String(i === at));
        if (i === at) o.scrollIntoView({ block: "nearest" });
      });
    }
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-expanded", "false");
    input.addEventListener("focus", () => { at = 0; draw(); });
    input.addEventListener("input", () => { at = 0; draw(); });
    input.addEventListener("blur", close);
    input.addEventListener("keydown", e => {
      if (e.key === "Escape") { close(); input.blur(); }
      if (!pop) return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        at = (at + (e.key === "ArrowDown" ? 1 : found.length - 1)) % Math.max(found.length, 1);
        mark();
      }
      if (e.key === "Enter" && found[at]) { e.preventDefault(); const l = found[at]; close(); choose(l); }
    });
    return { close };
  }

  // A button that shows the chosen language with its logo and opens the list.
  function picker(host, langs, current, choose, small) {
    const wrap = el("div", { class: "picker" + (small ? " small" : "") });
    const button = el("button", { class: "pick-btn", type: "button", "aria-haspopup": "listbox" });
    const show = l => button.replaceChildren(logo(l, small ? "" : "lg"), l.n, el("small", { text: "#" + l.r }));
    show(current);
    button.addEventListener("click", () => {
      if (wrap.querySelector(".pop")) return;
      const input = el("input", { type: "search", placeholder: "Find a language", autocomplete: "off", spellcheck: "false" });
      const holder = el("div", { class: "pop" }, input);
      wrap.append(holder);
      suggest(input, holder, () => langs, l => { show(l); holder.remove(); button.focus(); choose(l); }, { max: 200, inline: true });
      input.addEventListener("blur", () => setTimeout(() => holder.remove(), 0));
      input.focus();
    });
    wrap.append(button);
    host.append(wrap);
    return { show };
  }

  function code(lang, title, text, links = []) {
    const pre = el("pre", {}, text.replace(/\n$/, "").split("\n").map(line => el("span", { text: line || " " })));
    const copy = el("button", { class: "btn", type: "button", text: "Copy" });
    copy.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(text); copy.textContent = "Copied"; }
      catch { copy.textContent = "Press Ctrl+C"; getSelection().selectAllChildren(pre); }
      setTimeout(() => { copy.textContent = "Copy"; }, 1400);
    });
    return el("div", { class: "code" },
      el("header", {}, el("strong", {}, logo(lang), lang.n), el("span", { text: title }), el("span", { class: "grow" }), ...links, copy), pre);
  }

  // Icons ---------------------------------------------------------------------
  const ICONS = {
    settings: '<path d="M4 7h9m5 0h2M4 17h3m5 0h8"/><circle cx="15.5" cy="7" r="2.3"/><circle cx="9.5" cy="17" r="2.3"/>',
    link: '<path d="M10.5 13.5a4 4 0 0 0 5.6 0l3-3a4 4 0 0 0-5.6-5.6l-1.2 1.2"/><path d="M13.5 10.5a4 4 0 0 0-5.6 0l-3 3a4 4 0 0 0 5.6 5.6l1.2-1.2"/>',
    image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><circle cx="9" cy="10" r="1.5"/><path d="m4.5 17.5 4.7-4.7 3.3 3.3 2.6-2.6 4.4 4.4"/>',
    data: '<path d="M12 4v10.5m0 0-4-4m4 4 4-4M5 19.5h14"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    down: '<path d="m7 10 5 5 5-5"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4 4"/>',
    swap: '<path d="M7 8h12m0 0-3-3m3 3-3 3M17 16H5m0 0 3-3m-3 3 3 3"/>',
    left: '<path d="m14 7-5 5 5 5"/>',
    right: '<path d="m10 7 5 5-5 5"/>',
  };
  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: 16, height: 16, fill: "none", stroke: "currentColor",
      "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
    svg.innerHTML = ICONS[name];
    return svg;
  }

  // A square icon button with its name on hover. run() may return a short word to show as done.
  function tool(name, label, run) {
    const button = el("button", { class: "tool", type: "button", "aria-label": label, "data-tip": label }, icon(name));
    button.addEventListener("click", async () => {
      if (button.classList.contains("busy")) return;
      button.classList.add("busy");
      const done = await run(button);
      button.classList.remove("busy");
      if (!done) return;
      // A failure keeps its icon: the check is only for work that happened.
      const failed = done.startsWith("Could not");
      if (!failed) button.replaceChildren(icon("check"));
      button.dataset.tip = done;
      button.classList.add(failed ? "failed" : "done");
      setTimeout(() => { button.replaceChildren(icon(name)); button.dataset.tip = label; button.classList.remove("done", "failed"); }, failed ? 2600 : 1500);
    });
    return button;
  }
  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
  }
  function download(name, blob) {
    const a = el("a", { href: URL.createObjectURL(blob), download: name });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }
  function csv(name, head, rows) {
    const cell = v => /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v);
    download(name, new Blob([[head, ...rows].map(r => r.map(cell).join(",")).join("\n") + "\n"], { type: "text/csv" }));
  }

  // Which languages the charts and the leaderboard show. Kept for the visit, and carried by a copied link.
  const picked = (() => {
    const all = data.langs || [];
    const known = s => all.some(l => l.s === s);
    const query = new URLSearchParams(location.search);
    const watchers = new Set();
    let hidden = new Set();
    if (query.get("only")) {
      const keep = new Set(query.get("only").split(","));
      hidden = new Set(all.filter(l => !keep.has(l.s)).map(l => l.s));
    } else if (query.get("hide")) hidden = new Set(query.get("hide").split(",").filter(known));
    else try { hidden = new Set(JSON.parse(sessionStorage.getItem("hidden") || "[]").filter(known)); } catch {}
    function changed() {
      try { sessionStorage.setItem("hidden", JSON.stringify([...hidden])); } catch {}
      watchers.forEach(fn => fn());
    }
    return {
      all,
      has: l => !hidden.has(l.s),
      hidden: slug => hidden.has(slug),
      list: () => all.filter(l => !hidden.has(l.s)),
      count: () => all.length - hidden.size,
      set(keep) { hidden = new Set(all.filter(l => !keep(l)).map(l => l.s)); changed(); },
      toggle(l) { if (!hidden.delete(l.s)) hidden.add(l.s); changed(); },
      // The shorter of the two lists goes in a link.
      query() {
        if (!hidden.size) return "";
        if (hidden.size === all.length) return "only=none";
        const shown = all.filter(l => !hidden.has(l.s)).map(l => l.s);
        return shown.length <= hidden.size ? "only=" + shown.join(",") : "hide=" + [...hidden].join(",");
      },
      watch(fn) { watchers.add(fn); },
    };
  })();

  // A panel that opens under its button and closes on Escape or a press outside.
  function popover(wrap, button, build) {
    let pop = null;
    const outside = e => { if (!wrap.contains(e.target)) close(); };
    const key = e => { if (e.key === "Escape") { close(); button.focus(); } };
    function close() {
      if (!pop) return;
      pop.remove(); pop = null;
      button.setAttribute("aria-expanded", "false");
      removeEventListener("pointerdown", outside, true);
      wrap.removeEventListener("keydown", key);
    }
    button.setAttribute("aria-expanded", "false");
    button.addEventListener("click", () => {
      if (pop) return close();
      pop = build(close);
      wrap.append(pop);
      button.setAttribute("aria-expanded", "true");
      addEventListener("pointerdown", outside, true);
      wrap.addEventListener("keydown", key);
      const first = pop.querySelector("input,button,select");
      if (first) first.focus();
    });
    return { close, redraw: () => { if (pop) { const next = build(close); pop.replaceWith(next); pop = next; } } };
  }

  // "40 of 83 languages": search, tick and untick, or take a preset.
  function selector(host, languages = () => picked.all, rank = l => l.r) {
    const wrap = el("div", { class: "picker free" });
    const button = el("button", { class: "btn sel", type: "button", "aria-haspopup": "dialog" });
    const label = () => {
      const all = languages(), count = all.filter(picked.has).length;
      button.replaceChildren(el("span", { text: count === all.length ? `${count} languages` : `${count} of ${all.length}` }), icon("down"));
      button.classList.toggle("on", count !== all.length);
    };
    let refresh = () => {};
    popover(wrap, button, () => {
      const input = el("input", { type: "search", placeholder: "Search languages", autocomplete: "off", spellcheck: "false", "aria-label": "Search languages" });
      const all = languages();
      const ranks = new Map(all.map((l, i) => [l, rank(l, i)]));
      const list = el("div", { class: "checks" });
      const draw = () => {
        const found = all.filter(l => matches(l, input.value));
        list.replaceChildren(...(found.length ? found.map(l => {
          const box = el("input", { type: "checkbox", value: l.s });
          box.checked = picked.has(l);
          box.addEventListener("change", () => picked.toggle(l));
          return el("label", {}, box, logo(l), el("span", { text: l.n }), el("small", { text: "#" + ranks.get(l) }));
        }) : [el("div", { class: "none", text: "No language matches" })]));
      };
      const preset = (text, keep) => el("button", { class: "chip", type: "button", text, onclick: () => { picked.set(keep); draw(); } });
      input.addEventListener("input", draw);
      refresh = () => { for (const box of list.querySelectorAll("input")) box.checked = !picked.hidden(box.value); };
      draw();
      return el("div", { class: "pop wide", role: "dialog", "aria-label": "Choose languages" }, input,
        el("div", { class: "chips" }, preset("Top 10", l => ranks.get(l) <= 10), preset("Top 25", l => ranks.get(l) <= 25),
          preset("All", () => true), preset("None", () => false)), list);
    });
    picked.watch(() => { label(); refresh(); });
    label();
    wrap.append(button);
    host.append(wrap);
    return label;
  }

  // A scroll bar that is always there to see and grab, with a step button at each end.
  function rail(box) {
    const behavior = () => matchMedia("(prefers-reduced-motion:reduce)").matches ? "instant" : "smooth";
    const thumb = el("i");
    const track = el("div", { class: "track" }, thumb);
    const step = dir => el("button", { class: "tool", type: "button", "aria-label": dir < 0 ? "Scroll left" : "Scroll right",
      onclick: () => box.scrollBy({ left: dir * box.clientWidth * 0.8, behavior: behavior() }) }, icon(dir < 0 ? "left" : "right"));
    const back = step(-1), on = step(1);
    const bar = el("div", { class: "rail" }, back, track, on);
    function place() {
      const span = box.scrollWidth - box.clientWidth;
      bar.hidden = span <= 1;
      if (bar.hidden) return;
      const size = Math.min(1, Math.max(box.clientWidth / box.scrollWidth, 36 / track.clientWidth));
      thumb.style.width = (size * 100).toFixed(2) + "%";
      thumb.style.left = (box.scrollLeft / span * (1 - size) * 100).toFixed(2) + "%";
      back.disabled = box.scrollLeft <= 0;
      on.disabled = box.scrollLeft >= span - 1;
    }
    let grab = null;
    thumb.addEventListener("pointerdown", e => { grab = { x: e.clientX, left: box.scrollLeft }; thumb.setPointerCapture(e.pointerId); e.preventDefault(); });
    thumb.addEventListener("pointermove", e => {
      if (grab) box.scrollLeft = grab.left + (e.clientX - grab.x) * (box.scrollWidth - box.clientWidth) / Math.max(1, track.clientWidth - thumb.offsetWidth);
    });
    thumb.addEventListener("lostpointercapture", () => { grab = null; });
    track.addEventListener("click", e => {
      if (e.target !== track) return;
      const at = (e.clientX - track.getBoundingClientRect().left) / track.clientWidth;
      box.scrollTo({ left: at * box.scrollWidth - box.clientWidth / 2, behavior: behavior() });
    });
    box.addEventListener("scroll", place, { passive: true });
    new ResizeObserver(place).observe(box);
    box.after(bar);
    return place;
  }

  const cache = new Map();
  function load(path) {
    if (!cache.has(path)) cache.set(path, fetch(root + "data/" + path).then(r => { if (!r.ok) throw new Error(path); return r.json(); })
      .catch(error => { cache.delete(path); throw error; }));
    return cache.get(path);
  }

  // Header: theme switch and language search.
  const menu = document.querySelector(".menu");
  const header = menu.closest("header");
  const setMenu = open => menu.setAttribute("aria-expanded", String(open));
  menu.addEventListener("click", () => setMenu(menu.getAttribute("aria-expanded") !== "true"));
  document.addEventListener("click", e => { if (!menu.contains(e.target)) setMenu(false); });
  header.addEventListener("focusout", e => { if (!header.contains(e.relatedTarget)) setMenu(false); });
  header.addEventListener("keydown", e => {
    if (e.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
      setMenu(false);
      menu.focus();
    }
  });
  const html = document.documentElement;
  document.getElementById("theme").addEventListener("click", () => {
    const dark = html.dataset.theme ? html.dataset.theme === "dark" : matchMedia("(prefers-color-scheme:dark)").matches;
    html.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("theme", html.dataset.theme); } catch {}
  });
  const find = document.getElementById("find");
  const ranked = rows => rows.map(l => ({ ...l, r: l.overall.rank })).sort((a, b) => a.r - b.r);
  let all = data.langs ? ranked(data.langs) : null;
  if (!all) find.addEventListener("focus", () => load("index.json").then(d => { all = ranked(d.languages); find.dispatchEvent(new Event("input")); }), { once: true });
  suggest(find, find.parentElement, () => all || [], l => { location.href = root + "languages/" + l.s + "/"; }, { max: 8 });
  addEventListener("keydown", e => {
    if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) { e.preventDefault(); find.focus(); }
  });

  // Any command line with a Copy button beside it.
  document.addEventListener("click", async event => {
    const button = event.target.closest("[data-copy]");
    if (!button) return;
    const code = button.parentElement.querySelector("code");
    try { await navigator.clipboard.writeText(code.textContent); button.textContent = "Copied"; }
    catch { button.textContent = "Press Ctrl+C"; getSelection().selectAllChildren(code); }
    setTimeout(() => { button.textContent = "Copy"; }, 1400);
  });

  return { root, data, el, fmt, against, measures, values, logo, chart, tabs, suggest, picker, code, load,
    icon, tool, copyText, download, csv, picked, popover, selector, rail, matches };
})();
