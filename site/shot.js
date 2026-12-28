"use strict";

// Draws a chart as a PNG in the colours of the theme on screen, so the file
// matches what the reader was looking at.
const Shot = (() => {
  const SCALE = 2, PAD = 40;
  const font = (size, weight = 400) => `${weight} ${size}px Geist, system-ui, sans-serif`;

  function theme() {
    const html = document.documentElement, css = getComputedStyle(html);
    const get = name => css.getPropertyValue(name).trim();
    return {
      bg: get("--bg"), ink: get("--ink"), text: get("--text"), muted: get("--muted"), faint: get("--faint"),
      line: get("--line"), neutral: get("--neutral"),
      dark: html.dataset.theme ? html.dataset.theme === "dark" : matchMedia("(prefers-color-scheme:dark)").matches,
    };
  }

  // An SVG with no size of its own draws as nothing on a canvas, so it gets one.
  const marks = new Map();
  function mark(lang) {
    if (!marks.has(lang.g)) marks.set(lang.g, (async () => {
      let src = LI.root + "logos/" + lang.g;
      if (lang.g.endsWith(".svg")) {
        const doc = new DOMParser().parseFromString(await (await fetch(src)).text(), "image/svg+xml");
        const svg = doc.documentElement;
        const box = (svg.getAttribute("viewBox") || "").split(/[\s,]+/).map(Number);
        const w = box[2] > 0 ? box[2] : parseFloat(svg.getAttribute("width")) || 64;
        const h = box[3] > 0 ? box[3] : parseFloat(svg.getAttribute("height")) || 64;
        svg.setAttribute("width", 96);
        svg.setAttribute("height", Math.round(96 * h / w));
        src = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml" }));
      }
      const img = new Image();
      img.src = src;
      await img.decode();
      return img;
    })().catch(() => null));
    return marks.get(lang.g);
  }

  function box(g, x, y, w, h, r) {
    g.beginPath();
    if (g.roundRect) g.roundRect(x, y, w, h, r); else g.rect(x, y, w, h);
  }

  // The logo sits inside a square of the given size, on a white chip in the dark theme as on the page.
  function stamp(g, t, img, x, y, size) {
    if (t.dark) { g.fillStyle = "#fff"; box(g, x, y, size, size, 4); g.fill(); }
    if (!img) return;
    const inner = t.dark ? size - 4 : size, k = Math.min(inner / img.width, inner / img.height);
    const w = img.width * k, h = img.height * k;
    g.drawImage(img, x + (size - w) / 2, y + (size - h) / 2, w, h);
  }

  function sheet(w, h, t, { title, note, foot }) {
    const c = document.createElement("canvas");
    c.width = w * SCALE;
    c.height = h * SCALE;
    const g = c.getContext("2d");
    g.scale(SCALE, SCALE);
    g.fillStyle = t.bg;
    g.fillRect(0, 0, w, h);
    g.fillStyle = t.ink; g.font = font(22, 600); g.fillText(title, PAD, PAD + 18);
    g.fillStyle = t.muted; g.font = font(13); g.fillText(note, PAD, PAD + 42, w - PAD * 2);
    g.strokeStyle = t.line; g.lineWidth = 1;
    g.beginPath(); g.moveTo(PAD, h - 54); g.lineTo(w - PAD, h - 54); g.stroke();
    g.fillStyle = t.ink; g.font = font(13, 600); g.fillText("Agentic Language Index", PAD, h - 28);
    g.fillStyle = t.muted; g.font = font(12); g.textAlign = "right"; g.fillText(foot, w - PAD, h - 28); g.textAlign = "left";
    return [c, g];
  }
  const file = c => new Promise((done, fail) => c.toBlob(b => b ? done(b) : fail(new Error("no image")), "image/png"));
  const ready = () => Promise.all([document.fonts.load(font(12)), document.fonts.load(font(12, 600))]).catch(() => {});

  function hatch(g, t) {
    const c = document.createElement("canvas");
    c.width = c.height = 12;
    const p = c.getContext("2d");
    p.strokeStyle = t.ink; p.lineWidth = 3;
    for (const d of [-12, 0, 12]) { p.beginPath(); p.moveTo(d, 12); p.lineTo(d + 12, 0); p.stroke(); }
    const fill = g.createPattern(c, "repeat");
    if (fill.setTransform) fill.setTransform(new DOMMatrix().scale(1 / SCALE));
    return fill;
  }

  function clip(g, text, max) {
    if (g.measureText(text).width <= max) return text;
    let cut = text;
    while (cut.length > 1 && g.measureText(cut + "…").width > max) cut = cut.slice(0, -1);
    return cut + "…";
  }

  // rows: [{lang, v, s}] best first, as the chart on the page has them.
  async function bars({ title, note, foot, rows, measure, look, ref }) {
    await ready();
    const t = theme(), n = rows.length;
    const step = Math.max(30, Math.min(64, 1120 / n)), wide = Math.min(step - 6, 44);
    const w = Math.max(760, Math.round(n * step + PAD * 2));
    const top = PAD + 86, stack = 300, h = top + stack + 36 + 104 + 64;
    const [c, g] = sheet(w, h, t, { title, note, foot });
    const peak = Math.max(ref, ...rows.map(r => r.s)) || 1;
    const imgs = await Promise.all(rows.map(r => mark(r.lang)));
    const size = look.label || 12, stripes = hatch(g, t);
    if (look.ref !== false) {
      const y = top + stack * (1 - ref / peak);
      g.strokeStyle = t.faint; g.setLineDash([5, 4]);
      g.beginPath(); g.moveTo(PAD, y); g.lineTo(w - PAD, y); g.stroke();
      g.setLineDash([]);
    }
    rows.forEach(({ lang, v, s }, i) => {
      const cx = PAD + i * step + step / 2, tall = Math.max(2, stack * s / peak), y = top + stack - tall;
      box(g, cx - wide / 2, y, wide, tall, [5, 5, 2, 2]);
      if (lang.n === "C" && !measure.overall) { g.fillStyle = stripes; g.fill(); g.strokeStyle = t.ink; g.stroke(); }
      else { g.fillStyle = lang.c || t.neutral; g.fill(); }
      if (measure.overall && s > v.low) {
        g.save();
        g.clip();
        g.fillStyle = stripes;
        g.globalAlpha = 0.6;
        g.fillRect(cx - wide / 2, y, wide, stack * (s - v.low) / peak);
        g.restore();
      }
      if (look.values !== false) {
        g.fillStyle = t.text; g.font = font(size - 1, 500); g.textAlign = "center";
        g.fillText(measure.text(v), cx, y - 5);
      }
      stamp(g, t, imgs[i], cx - 10, top + stack + 8, 20);
      g.save();
      g.translate(cx + 2, top + stack + 40);
      g.rotate(-50 * Math.PI / 180);
      g.fillStyle = t.muted; g.font = font(size); g.textAlign = "right"; g.textBaseline = "top";
      g.fillText(clip(g, lang.n, 118), 0, 0);
      g.restore();
    });
    return file(c);
  }

  // scene: what the page's scatter drew, in its own 1000-wide coordinates.
  async function plot({ title, note, foot, scene }) {
    await ready();
    const t = theme(), w = 1280, top = PAD + 66, k = (w - PAD * 2) / scene.W;
    const h = Math.round(top + scene.H * k + 70);
    const [c, g] = sheet(w, h, t, { title, note, foot });
    const imgs = await Promise.all(scene.points.map(p => mark(p.l)));
    g.save();
    g.translate(PAD, top);
    g.scale(k, k);
    g.strokeStyle = t.line; g.lineWidth = 1;
    for (const [x1, y1, x2, y2] of scene.lines) { g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke(); }
    g.font = font(11); g.fillStyle = t.muted;
    for (const s of scene.texts) { g.textAlign = { start: "left", middle: "center", end: "right" }[s.anchor]; g.fillText(s.text, s.x, s.y); }
    if (scene.line && scene.line.length > 1) {
      g.strokeStyle = t.ink; g.lineWidth = 1.5;
      g.beginPath();
      scene.line.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
      g.stroke();
    }
    scene.points.forEach((p, i) => {
      g.globalAlpha = p.dim ? 0.3 : 1;
      box(g, p.x - 9, p.y - 9, 18, 18, 4);
      g.fillStyle = "#fff"; g.fill();
      g.strokeStyle = p.ring ? t.ink : t.line; g.lineWidth = p.ring ? 1.5 : 1; g.stroke();
      const img = imgs[i];
      if (img) {
        const f = Math.min(16 / img.width, 16 / img.height);
        g.drawImage(img, p.x - img.width * f / 2, p.y - img.height * f / 2, img.width * f, img.height * f);
      }
    });
    g.globalAlpha = 1;
    g.font = font(11, 500); g.fillStyle = t.ink;
    for (const s of scene.labels) { g.textAlign = { start: "left", middle: "center", end: "right" }[s.anchor]; g.fillText(s.text, s.x, s.y); }
    g.restore();
    return file(c);
  }

  return { bars, plot };
})();
