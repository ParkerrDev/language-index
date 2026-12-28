#!/usr/bin/env python3
"""Check the built site: every page, link, data file and source is present and consistent."""

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
errors = []


def need(ok, what):
    if not ok:
        errors.append(what)


def main():
    index = json.loads((DIST / "data/index.json").read_text())
    scopes = json.loads((DIST / "data/scopes.json").read_text())
    langs, programs = index["languages"], index["programs"]
    summary = index["summary"]
    need(len(langs) == summary["languages"] and len(programs) == summary["programs"], "counts")
    need(len({l["s"] for l in langs}) == len(langs), "duplicate slugs")
    need(sorted(l["r"] for l in langs)[0] == 1, "ranks start at one")
    base = next(l for l in langs if l["n"] == "C")
    need(base["x"] == [50.0] * 4, "C is the baseline at 50")
    if summary["edition"] >= 17:
        dev = (DIST / "development/index.html").read_text()
        inline = json.loads(re.search(r'<script id="data" type="application/json">(.+?)</script>', dev)[1])
        study = inline["development"]
        need(study == json.loads((DIST / "data/development/index.json").read_text()), "published components")
        with zipfile.ZipFile(DIST / "development/runner.zip") as runner:
            manifest = json.loads(runner.read("manifest.json"))
            need(set(runner.namelist()) == set(manifest) | {"manifest.json"}, "incomplete runner manifest")
            for path, value in manifest.items():
                need(hashlib.sha256(runner.read(path)).hexdigest() == value, "runner mismatch " + path)
        need(inline["langs"] == langs, "development and CLI versions differ")
        need(all(l["build"] is None or len(l["build"]) == 3 for l in langs), "build resources")
        need(base["build"] and min(base["build"]) > 0, "missing C compiler measurement")
        need(all(l["estimatedPass"] and l["estimatedPass"][0] > 0 and
                 l["estimatedPass"][1] == l["estimatedPass"][0] + (l["build"] or [0])[0]
                 for l in langs), "build and test estimate")
        need(set(study["counts"]) <= {l["n"] for l in langs}, "unlinked application port")
        need(sum(study["weights"].values()) == 100, "development weights")
        need(all(("score" in r) == (r["devices"] == len(study["labels"]))
                 for r in study["aggregate"].values()), "incomplete machine average")
    ids = [p["id"] for p in programs]
    need(all(p["title"] and p["does"] for p in programs), "every program has a title and a description")
    for lang in langs:
        slug = lang["s"]
        need((DIST / f"languages/{slug}/index.html").is_file(), f"page for {slug}")
        need((DIST / "logos" / lang["g"]).is_file(), f"logo for {slug}")
        need((DIST / f"sources/{slug}.zip").is_file(), f"sources for {slug}")
        code = json.loads((DIST / f"data/code/{slug}.json").read_text())
        need(list(code) == ids and all(code.values()), f"code for {slug}")
        need(all(slug in scopes["tasks"][t] for t in ids), f"program results for {slug}")
    for task in ids:
        need(len(json.loads((DIST / f"data/program/{task}.json").read_text())) == len(langs), f"code for {task}")
    for run in summary["history"]:
        need((DIST / "data/runs" / run["file"]).is_file(), f"trials {run['file']}")
    installer = (DIST / "bench.py").read_text()
    for name in ("bench-kit.zip", "bench-linux.zip"):
        digest = hashlib.sha256((DIST / name).read_bytes()).hexdigest()
        need(f'"{digest}"' in installer, f"installer does not pin {name}")
    need("ORIGIN" not in installer and "_DIGEST" not in installer, "installer has an unfilled placeholder")
    starter = (ROOT / "tools/port_template.py").read_text().replace("__NAME__", "Starter").replace("__KEY__", "starter")
    compile(starter, "port_template.py", "exec")
    for page in DIST.rglob("*.html"):
        text = page.read_text()
        for target in re.findall(r'(?:href|src)="([^"#?]+)', text):
            if re.match(r"[a-z]+:", target):
                continue
            path = (DIST / target.lstrip("/")) if target.startswith("/") else (page.parent / target)
            path = path.resolve()
            need(path.is_file() or (path / "index.html").is_file(), f"{page.relative_to(DIST)} links to missing {target}")
    # Every element the home script looks up by id must be in the home page.
    home = (DIST / "index.html").read_text()
    for name in sorted(set(re.findall(r'\$\("([a-z-]+)"\)', (DIST / "home.js").read_text()))):
        need(f'id="{name}"' in home, f"home.js needs #{name}")
    for path in [*DIST.rglob("*.html"), *DIST.glob("*.js"), *DIST.glob("*.css")]:
        text = path.read_text()
        if path.suffix == ".html":
            text = re.sub(r'<script id="data".*?</script>', "", text, flags=re.S)
        need(not re.search("[\u2013\u2014]", text), f"dash in {path.relative_to(DIST)}")
    if errors:
        print("\n".join(errors[:40]))
        sys.exit(f"{len(errors)} problems")
    pages = sum(1 for _ in DIST.rglob("*.html"))
    print(f"site ok: {pages} pages, {len(langs)} languages, {len(ids)} programs")


if __name__ == "__main__":
    main()
