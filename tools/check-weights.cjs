// Run after make site with node tools/check-weights.cjs.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const read = file => fs.readFileSync(path.join(__dirname, "../dist", file), "utf8");
const data = JSON.parse(read("index.html").match(/<script id="data" type="application\/json">(.+?)<\/script>/)[1]);
const { agentic: study } = data;
function load() {
  const LI = { data };
  vm.runInNewContext(read("weights.js"), { LI });
  return LI.weights;
}
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, a + " != " + b);
const model = load();
for (const [group, keys] of Object.entries(study.groups)) {
  const max = model.total(keys) * 10;
  const original = model.values(group);
  assert.equal(model.title(group).length > 0, true);
  for (const [i, key] of keys.entries()) {
    const target = Math.floor(max / 2);
    for (let tick = original[i]; tick <= target; tick++) model.adjust(group, i, tick);
    const stepped = model.values(group);
    model.reset();
    model.adjust(group, i, target);
    assert.deepEqual(model.values(group), stepped);
    model.adjust(group, i, max);
    for (const [name, row] of Object.entries(model.field)) {
      const g = model.result(name, group);
      const expected = row.parts[key] ?? 50;
      const unknown = row.parts[key] == null ? 100 : row.partial.includes(key) ? 200 / 3 : 0;
      close(g.score, expected);
      close(g.low, expected - unknown / 2);
      close(g.high, expected + unknown / 2);
      close(g.coverage, 100 - unknown);
      const loss = (100 - row.score) ** 2 + max / 1000 * ((100 - expected) ** 2 - (100 - row.groups[group].score) ** 2);
      close(model.result(name).score, 100 - Math.sqrt(loss));
    }
    model.adjust(group, i, 0);
    assert.equal(model.values(group).reduce((a, b) => a + b), max);
    const params = new URLSearchParams();
    model.write((k, v) => params.set(k, v));
    const copy = load();
    copy.restore(params);
    assert.equal(copy.values(group).join(), model.values(group).join());
    model.adjust(group, i, original[i]);
    assert.ok(!model.changed());
  }
  for (const invalid of ["-1", "0", "1e2", "1,1,1", "0," + max]) {
    model.restore(new URLSearchParams("w_" + group.toLowerCase() + "=" + invalid));
    assert.ok(!model.changed());
  }
}
console.log("Score bounds, single tests, keyboard steps, reset and shared weights passed");
