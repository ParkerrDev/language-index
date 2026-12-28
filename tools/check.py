#!/usr/bin/env python3
"""Check the built site: every page, link, data file and source is present and consistent."""

import hashlib
import io
import os
import socket
import gzip
import json
from math import isclose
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


def check_privacy():
    names = {socket.gethostname().split(".")[0], *os.getenv("PRIVATE_HOSTS", "").split()}
    blocked = [name.lower().encode() for name in names if len(name) >= 4 and name != "localhost"]

    def inspect(path, data):
        if path.endswith(".gz"):
            inspect(path[:-3], gzip.decompress(data))
        elif path.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as package:
                for item in package.namelist():
                    inspect(path + "/" + item, package.read(item))
        else:
            content = path.lower().encode() + b" " + data.lower()
            need(not any(name in content for name in blocked), "private host in " + path)
            need(not re.search(rb'"(?:hostname|nodename)"\s*:', content), "host field in " + path)

    for file in DIST.rglob("*"):
        if file.is_file():
            inspect(str(file.relative_to(DIST)), file.read_bytes())


def check_overall(langs, summary):
    home = (DIST / "index.html").read_text()
    inline = json.loads(re.search(r'<script id="data" type="application/json">(.+?)</script>', home)[1])
    study = json.loads((DIST / "data/overall.json").read_text())
    need(study == inline["agentic"] and langs == inline["langs"], "overall table differs from download")
    need(home.index('id="leaders"') < home.index('id="chart-panel"')
         < home.index('id="highlights"') < home.index('id="frontiers"')
         < home.index('id="overall"') < home.index('id="cli"') < home.index('id="frontier-panel"'),
         "keep the top ten in the intro and the benchmark grid above the table")
    need('name="index" value="overall" checked' in home and 'name="index" value="cli"' in home
         and '<section id="cli" hidden>' in home, "keep classic results behind the index switch")
    need(summary["snapshotLabel"] in home and summary["snapshot"] in home, "overall snapshot")
    need(study["version"] == summary["studyVersion"] and sum(study["weights"].values()) == 100, "overall weights")
    version = f'v{study["version"]}'
    need(home.count("<table ") == 1 and 'id="overall-table"' in home, "expected one leaderboard")
    need(f'class="version">{version}</span>' in home and
         f'aria-label="Scoring method {version}">{version}</a>' in home, "missing index or scoring version")
    need(f'Overall score {version}</h2>' in (DIST / "method/index.html").read_text(), "wrong method version")
    need(all(key not in home for key in ("chart-device", "overall-device", "device-metric")), "device selector")
    hosts = study["hosts"]
    need(set(hosts["workstation"]) == {l["n"] for l in langs}, "incomplete overall field")
    trials = DIST / "data/changes" / str(summary["edition"]) / "workstation.json.gz"
    submitted = json.loads(gzip.decompress(trials.read_bytes()))["rows"]
    need(summary["shared"] == summary["programs"] + len(study["workloads"]), "shared program count")
    for l in langs:
        row = hosts["workstation"][l["n"]]
        need([round(row["parts"][k], 2) for k in ("speed", "memory", "kernels")] == l["x"][1:],
             "classic score mismatch " + l["n"])
        need(row["parts"]["startup"] is not None, "missing startup score")
        if study["primary"] == "all":
            row = {**row, **study["aggregate"][l["n"]]}
        need(all(row[k] == v for k, v in l["overall"].items()), "inconsistent language score")
        slug = l["s"]
        source = json.loads((DIST / f"data/code/changes/{slug}.json").read_text())
        need(hashlib.sha256(source["text"].encode()).hexdigest() ==
             submitted[l["n"]]["lanes"][0]["sources"][source["file"]], "different displayed source")
        expected = {f"{slug}/{lane['threshold']}/{file}": digest for lane in submitted[l["n"]]["lanes"]
                    for file, digest in lane["sources"].items()}
        with zipfile.ZipFile(DIST / f"sources/changes/{slug}.zip") as bundle:
            need({p: hashlib.sha256(bundle.read(p)).hexdigest() for p in bundle.namelist()} == expected,
                 "source archive differs from measured sources for " + slug)
    for role, rows in hosts.items():
        need((DIST / "data/changes" / str(summary["edition"]) / (role + ".json.gz")).is_file(), "missing raw trials")
        need(all(rows["C"]["parts"][key] == 50 for key in study["common"] if key != "defect"),
             "reference cost scores for " + role)
        for name, row in rows.items():
            need(0 <= row["low"] <= row["score"] <= row["high"] <= 100, name + " invalid bounds")
            best, worst = row["possibleRank"]
            need(1 <= best <= row["rank"] <= worst <= len(rows), name + " invalid rank range")
            weights = {g: sum(study["weights"][k] for k in keys) / 100 for g, keys in study["groups"].items()}
            for field in ("low", "score", "high"):
                gap = sum(w * (100 - row["groups"][g][field]) ** 2 for g, w in weights.items())
                need(isclose(row[field], 100 - gap ** 0.5), f"{role} {name} invalid {field}")
            coverage = sum(w * row["groups"][g]["coverage"] for g, w in weights.items())
            need(isclose(row["coverage"], coverage), "missing evidence weight")
            for rival in row["dominatedBy"]:
                need(rows[rival]["low"] > row["high"], "Pareto reversal")
            need(set(row["omitRank"]) == weights.keys(), "missing rank sensitivity")
            need(set(row["runs"]) == set(study["workloads"]), "missing fresh task")
            need(row["programScores"].keys() == row["runs"].keys() and
                 isclose(sum(row["programScores"].values()) / len(row["runs"]), row["parts"]["fresh"]),
                 "new program scores")
            if "pair" in row["partial"]:
                need(row["pairCores"] is None, "unknown parallel resource cost")
            else:
                need(isclose(row["pairCores"] * row["pairElapsed"], row["pair"][1]), "parallel CPU use")
            probe = row["probe"]
            need(row["parts"]["defect"] == (50 * (probe["identifier"] + probe["located"])
                                            if probe["rejected"] else 0), "diagnostic score")
    complete = set.intersection(*(set(hosts.get(k, {})) for k in study["devices"]))
    need(complete == set(study["aggregate"]), "invalid combined field")
    for name, combined in study["aggregate"].items():
        for key in ("score", "low", "high", "coverage", "common"):
            need(isclose(combined[key], sum(hosts[k][name][key] for k in study["devices"]) /
                         len(study["devices"])), "unequal device weight")
    with zipfile.ZipFile(DIST / "development/overall.zip") as package:
        manifest = json.loads(package.read("manifest.json"))
        config = json.loads(package.read("edition.json"))
        need(config["edition"] == summary["edition"] and config["seed"] == study["seed"], "portable edition")
        need("__main__.py" in manifest and "evaluation/matched/development/programs/suite.c" in manifest,
             "missing native entry point or application")
        need(set(manifest) == set(package.namelist()) - {"manifest.json"}, "portable manifest")
        for p, digest in manifest.items():
            need(hashlib.sha256(package.read(p)).hexdigest() == digest, "portable runner mismatch " + p)
    for key in re.findall(r'\$\("([a-z-]+)"\)', (DIST / "overall.js").read_text()):
        need(f'id="{key}"' in home, f"overall.js needs #{key}")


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
        check_privacy()
        check_overall(langs, summary)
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
