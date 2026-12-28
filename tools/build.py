#!/usr/bin/env python3
"""Build the Agentic Language Index site into dist/ from the published study."""

import colorsys
import hashlib
import html
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
META = ROOT / "meta"
DIST = ROOT / "dist"
REPO = "https://github.com/ParkerrDev/language-index"
ORIGIN = os.environ.get("INDEX_ORIGIN", "https://language-index.parkerhunt.me").rstrip("/")
KIT = ROOT / "kit"

sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from evaluation.matched import ports, publish, toolchains  # noqa: E402
from evaluation.matched.cases import TASKS  # noqa: E402

E = html.escape
CATEGORIES = dict(Development="Compiler", Execution="Runtime", Source="Source", Checks="Checks")


def kit_names():
    """Languages the downloadable kit runs from prebuilt programs, in board order."""
    import zipfile
    with zipfile.ZipFile(KIT / "bench-linux.zip") as archive:
        return list(json.loads(archive.read("native/manifest.json"))["entries"])


def slugs(names):
    """URL names. A parenthetical is kept only when two entries would collide."""
    def plain(name, keep):
        text = name if keep else re.sub(r"\s*\(.*?\)", "", name)
        text = text.replace("++", "pp").replace("#", "sharp").lower()
        return re.sub(r"[^a-z0-9]+", "-", text).strip("-")

    short = [plain(n, False) for n in names]
    out = {}
    for name, slug in zip(names, short):
        out[name] = slug if short.count(slug) == 1 or "(" not in name else plain(name, True)
    if len(set(out.values())) != len(names):
        raise ValueError("language slugs collide")
    return out


def tone(color):
    """Hold a logo colour at a mid lightness so one value reads on white and on black."""
    if not color:
        return None
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, min(max(l, 0.46), 0.60), s)
    return "#%02x%02x%02x" % tuple(round(255 * x) for x in (r, g, b))


def ranking(study):
    return study["aggregate"] if study["primary"] == "all" else study["hosts"]["workstation"]


def short_version(name, impl, text):
    if text.startswith("sha256:"):
        return "build " + text[7:15]
    found = re.search(r"\d+(?:\.\d+)+", text)
    if found:
        return f"{impl} {found[0]}" if impl and impl.lower() != name.lower() else found[0]
    return text.removeprefix(name).strip() or text


def sig(x, digits=4):
    return float(f"{x:.{digits}g}")


def study():
    data = publish.study()
    meta = json.loads((META / "languages.json").read_text())
    programs = {}
    if (META / "programs.json").is_file():
        programs = json.loads((META / "programs.json").read_text())
    names = list(data["overall"])
    slug = slugs(names)
    index = data["index"]
    run_name, run = next(iter(data["history"].items()))
    family_of = dict(TASKS)
    tasks = list(TASKS)

    def rank(scores):
        order = sorted(scores, key=lambda n: -scores[n])
        return {n: i + 1 for i, n in enumerate(order)}

    task_rank = {t: rank({n: index["tasks"][t][n][0] for n in names}) for t in tasks}
    langs, details = [], {}
    for name in names:
        info = dict(meta.get(name, {}))
        module = ports.CATALOGUE.get(name)
        if module:
            info.setdefault("source", module.SOURCE)
            info.setdefault("license", module.LICENSE)
            info["revision"] = module.REVISION
        impl = info.get("impl", "")
        version = data["versions"][name]
        test = data["tests"].get(name)
        plan = toolchains.plan(name)
        measured = {**data["agentic"]["hosts"]["workstation"][name], **ranking(data["agentic"])[name]}
        row = dict(
            n=name, s=slug[name], g=info["logo"], c=tone(info.get("color")),
            v=short_version(name, impl, version),
            r=data["ranks"][name], rr=index["rankRange"][name],
            x=index["overall"][name],
            m=[sig(data["overall"][name][0]), sig(data["overall"][name][1]),
               round(data["overall"][name][2]), round(data["overall"][name][3])],
            st=sig(data["startup"]["ms"][name]) if data.get("startup") else None,
            build=data.get("builds", {}).get(name),
            estimatedPass=data.get("estimatedPass", {}).get(name),
            overall={key: measured[key] for key in ("score", "rank", "low", "high", "coverage", "clean", "pair", "partial")},
            vc=[sig(test["ratio"], 3), sig(test["interval"][0], 3), sig(test["interval"][1], 3)] if test else None,
            cat=bool(module),
        )
        langs.append(row)
        code = {t: ports.kernel(name, t, i) for i, t in enumerate(tasks)}
        files = toolchains.files(name)
        ext = ports.LANGS[name]
        details[name] = dict(
            row=row,
            info=dict(
                site=info.get("site"), source=info.get("source"), license=info.get("license"),
                revision=info.get("revision"), impl=impl, version=version,
                note=data["notes"].get(name), build=plan.get("build"), run=plan.get("run"),
                files=sorted(files), folder=ext,
                robust=data["robustness"][name],
                p=test["adjusted"] if test else None,
            ),
            tasks={
                t: [sig(data["tasks"][t][name][0]), round(data["tasks"][t][name][2]),
                    round(data["tasks"][t][name][3]), *index["tasks"][t][name], task_rank[t][name]]
                for t in tasks
            },
            families={f: index["families"][f][name] for f in data["programs"]},
            code=code,
            sources=files,
            changes=data["changeSources"][name],
        )
    langs.sort(key=lambda r: (r["r"], r["n"]))
    scopes = dict(
        families={
            f: {slug[n]: [*index["families"][f][n], sig(data["families"][f][n][0]),
                          round(data["families"][f][n][2]), round(data["families"][f][n][3])]
                for n in names}
            for f in data["programs"]
        },
        tasks={
            t: {slug[n]: [*index["tasks"][t][n], sig(data["tasks"][t][n][0]),
                          round(data["tasks"][t][n][2]), round(data["tasks"][t][n][3])]
                for n in names}
            for t in tasks
        },
    )
    finished = datetime.fromisoformat(run["finished"])
    study = data["agentic"]
    snapshot = max(datetime.fromisoformat(t) for t in (
        *study["finished"].values(), *(item["finished"] for item in data["development"]["hosts"].values()),
        run["finished"], data["correctness"]["finished"], data["startup"]["finished"]))
    summary = dict(
        edition=run["edition"], finished=run["finished"], revision=run["revision"],
        snapshot=snapshot.isoformat(), snapshotLabel=f"{snapshot.day} {snapshot:%B %Y, %H:%M:%S} UTC",
        studyVersion=study["version"], shared=len(tasks) + len(study["workloads"]),
        extra=data["correctness"]["outputs"],
        date=f"{finished.day} {finished:%B %Y}, {finished:%H:%M} UTC",
        run=run_name, languages=len(names), programs=len(tasks), families=len(data["programs"]),
        launches=data["measured"],
        cpu=data["model"], risks=data["host"]["risks"], batch=data["batch"],
        versionChanges=data.get("versionChanges", []),
        history=[dict(edition=v["edition"], finished=v["finished"][:10], languages=v["implementations"],
                      file=k, sha256=v["sha256"]) for k, v in data["history"].items()],
        volume=dict(sizes=data["volume"]["sizes"], skipped=data["volume"].get("skipped", {}))
        if data.get("volume") else None,
    )
    program_list = [
        dict(id=t, family=family_of[t], title=programs.get(t, {}).get("title") or t.replace("_", " ").capitalize(),
             does=programs.get(t, {}).get("does", ""))
        for t in tasks
    ]
    return dict(langs=langs, details=details, scopes=scopes, summary=summary,
                development=data.get("development"), agentic=study,
                programs=program_list, families=data["programs"], excluded=data["excluded"],
                volume=data.get("volume"))


# Pages ---------------------------------------------------------------------

MARK = ('<svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><path d="'
        'M8.5 7.8v-3.4a3.5 3.5 0 0 1 7 0v3.4zM4.625 15.45v-3.4a3.5 3.5 0 0 1 7 0v3.4zM12.375 15.45v-3.4a3.5 3.5 0 0 1 7 0v3.'
        '4zM0.75 23.1v-3.4a3.5 3.5 0 0 1 7 0v3.4zM8.5 23.1v-3.4a3.5 3.5 0 0 1 7 0v3.4zM16.25 23.1v-3.4a3.5 3.5 0 0 1 7 0v3.4z"/></svg>')
GITHUB = ('<svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 '
          '2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52'
          '-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08'
          '-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56'
          '.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42'
          '-3.58-8-8-8"/></svg>')
TERMINAL = ('<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" '
            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m5 8 4 4-4 4"/><path d="M12 16h7"/></svg>')
PLUS = ('<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>')
THEME = ('<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" '
         'stroke-width="1.6"/><path fill="currentColor" d="M12 3.5a8.5 8.5 0 0 1 0 17z"/></svg>')


class Builder:
    def __init__(self, data):
        self.data = data
        self.stamps = {}

    def asset(self, path, depth):
        """Relative link with a content stamp, so a deploy never serves a stale file."""
        if path not in self.stamps:
            self.stamps[path] = hashlib.sha256((SITE / path).read_bytes()).hexdigest()[:10]
        return ("/" if depth is None else "../" * depth) + path + "?v=" + self.stamps[path]

    def shell(self, *, title, description, body, depth, page, scripts=(), inline=None, path=""):
        up = "/" if depth is None else "../" * depth
        nav = "".join(
            f'<a href="{up}{href}"{" aria-current=page" if key == page else ""}>{label}</a>'
            for key, href, label in (("home", "", "Leaderboard"), ("development", "development/", "Development"),
                                     ("compare", "compare/", "Compare"),
                                     ("programs", "programs/", "Programs"), ("method", "method/", "Method"),
                                     ("submit", "submit/", "Submit"))
        )
        s = self.data["summary"]
        canonical = f'<link rel="canonical" href="{ORIGIN}/{path}">' if ORIGIN else ""
        data = (f'<script id="data" type="application/json">{json.dumps(inline, separators=(",", ":")).replace("</", "<\\/")}</script>'
                if inline is not None else "")
        tags = "".join(f'<script src="{self.asset(src, depth)}"></script>' for src in ("app.js", *scripts))
        return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(description)}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(description)}">
<meta name="color-scheme" content="light dark">
{canonical}
<link rel="icon" href="{up}favicon.svg" type="image/svg+xml">
<link rel="preload" href="{up}fonts/geist.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{self.asset("app.css", depth)}">
<script>try{{var t=localStorage.getItem("theme");if(t)document.documentElement.dataset.theme=t}}catch(e){{}}</script>
</head>
<body data-root="{up}">
<header class="top">
<div class="wrap bar">
<a class="brand" href="{up}">{MARK}<span>Agentic Language Index</span><span class="version">v{s["studyVersion"]}</span></a>
<button class="menu btn" type="button" aria-controls="sections" aria-expanded="false">Menu</button>
<nav id="sections" aria-label="Sections">{nav}</nav>
<div class="tools">
<label class="search"><span class="sr">Find a language</span><input id="find" type="search" placeholder="Find a language" autocomplete="off" spellcheck="false"><kbd>/</kbd></label>
<button id="theme" class="icon" type="button" aria-label="Switch between light and dark" title="Switch between light and dark">{THEME}</button>
<a class="icon" href="{REPO}" aria-label="Source on GitHub" title="Source on GitHub">{GITHUB}</a>
</div>
</div>
</header>
<main class="wrap">
{body}
</main>
<footer class="wrap foot">
<p>Edition {s["edition"]} · {self.snapshot()} · {s["languages"]} languages · {s["shared"]} shared programs</p>
<p>The author of <a href="https://metal-lang.org/">Metal</a> runs this index and includes Metal in the rankings. <a href="{up}method/">Method</a> · <a href="{REPO}">Source</a></p>
</footer>
{data}{tags}
</body>
</html>
"""

    def snapshot(self):
        """Completion time across the records used on the overall board."""
        s = self.data["summary"]
        return f'<time datetime="{s["snapshot"]}">{s["snapshotLabel"]}</time>'

    def home(self):
        s = self.data["summary"]
        order = [row["n"] for row in self.data["langs"]]
        kit = sorted(kit_names(), key=order.index)
        study = self.data["agentic"]
        body = f"""
<section class="intro" id="workflow">
<div class="overview">
<div>
<p class="snapshot">Edition {s["edition"]} <time datetime="{s["snapshot"]}" title="{s["snapshotLabel"]}">{s["snapshotLabel"].split(",")[0]}</time></p>
<h1>Language benchmarks <span>for AI agents</span></h1>
<p class="lede">Compare build times, runtime costs and compiler checks across {s["languages"]} languages running the same <a href="programs/">{s["shared"]} programs</a>.</p>
<p class="actions"><a class="btn primary" href="compare/">Compare languages</a><button class="btn" type="button" id="run-open" aria-expanded="false" aria-controls="run">{TERMINAL}Run locally</button><a class="btn ghost" href="submit/">{PLUS}Add a language</a></p>
</div>
<figure class="leaders" aria-labelledby="leaders-title">
<figcaption><h2 id="leaders-title">Top scores</h2><a href="#overall">Full table</a></figcaption>
<ol id="leaders"></ol>
</figure>
</div>
<div class="runbox" id="run" hidden>
<div class="panel-head">
<h2>Run locally</h2>
<div class="seg" id="run-mode" role="tablist" aria-label="What to run"></div>
</div>
<p class="sub" id="native-note"><a href="development/overall.zip" download>Download overall.zip</a> and inspect the files. Use Linux or Apple silicon with Python 3.11 or later, <code>cc</code> and <code>gcc</code>. <a href="method/#native">Setup instructions</a></p>
<div class="command"><code id="run-command" data-base="curl -fsSL {ORIGIN}/bench.py | python3 -I -">curl -fsSL {ORIGIN}/bench.py | python3 -I -</code><button class="btn" type="button" data-copy>Copy</button></div>
<p class="sub" id="run-note"></p>
<p class="sub" id="kit-note" hidden>Linux x86-64 with Python 3.10 or later runs {E(", ".join(kit))}. macOS and other Linux CPUs run C and Python with a C compiler. The script saves results in a new folder. It installs nothing and uploads nothing. <a href="bench.py">Read the installer</a> · <a href="{REPO}#run-the-benchmarks">More options</a></p>
</div>
</section>
<section class="panel" id="chart-panel" aria-labelledby="chart-title">
<div class="panel-head">
<h2 id="chart-title">Overall score</h2>
<div class="seg" id="index-mode" role="group" aria-label="Benchmark">
<label><input type="radio" name="index" value="overall" checked>Overall v{s["studyVersion"]}</label>
<label><input type="radio" name="index" value="cli">Classic CLI</label>
</div>
</div>
<div class="toolbar">
<div class="seg" id="chart-measure" role="tablist" aria-label="Measure"></div>
<div id="chart-select"></div><div class="kit" id="chart-tools"></div>
</div>
<div class="chart-key">
<p id="chart-note" class="sub"></p>
<nav aria-label="Results"><a href="#highlights">Benchmarks</a><a href="#pareto">Pareto charts</a><a href="#overall">Full table</a></nav>
</div>
<div class="chart-body">
<div id="weight-panel" hidden></div>
<div class="chart-plot">
<div class="scroller" id="chart" tabindex="0" aria-label="Languages ranked by score. Scroll sideways." aria-describedby="chart-note"></div>
</div></div>
</section>
<section id="highlights" aria-labelledby="highlights-title">
<h2 id="highlights-title">Leaders by benchmark</h2>
<p class="sub">Taller bars rank higher. <span id="weight-guide">Select a test name to see how it scores.</span></p>
<div class="trio" id="benchmarks"></div>
</section>
<section id="pareto" aria-labelledby="pareto-title">
<h2 id="pareto-title">Pareto frontiers</h2>
<p class="sub">Lower and farther left is better. No language beats a circled one on either measure without losing on the other.</p>
<div class="trio" id="frontiers"></div>
</section>
<section class="panel workflow" id="overall">
<div class="panel-head">
<div><h2><span id="board-title">Overall leaderboard</span> <a id="board-version" class="version" href="method/#overall" aria-label="Scoring method v{s["studyVersion"]}">v{s["studyVersion"]}</a></h2>
<p class="sub" id="overall-note"></p>
<p class="sub" id="published-note" hidden>The table uses published weights. <a href="#chart-panel">View custom scores</a></p></div>
<a class="sub" id="board-method" href="method/#overall">How scoring works</a>
</div>
<div class="toolbar">
<div class="controls">
<label class="select named"><span class="sr">Columns</span><select id="overall-view"></select></label>
<label class="select named" hidden><span>Programs</span><select id="scope"></select></label>
</div>
<div class="controls"><label class="search inline"><span class="sr">Filter languages</span><input id="overall-search" type="search" placeholder="Filter languages" autocomplete="off" spellcheck="false"></label>
<div id="board-select" hidden></div>
<button id="overall-csv" type="button" class="btn">CSV</button><div class="kit" id="board-tools"></div></div></div>
<div class="study-scroll builds" tabindex="0" role="region" aria-label="Overall results">
<table class="board study-table" id="overall-table" aria-describedby="overall-note"><thead></thead><tbody></tbody></table></div>
<div class="board-foot"><p class="sub" id="overall-status" role="status"></p>
<p class="sub"><a href="development/">Application trials</a> · <a href="data/overall.json" download>Score data</a></p></div>
</section>
<section id="cli" hidden>
<div class="panel-head"><div><h2>Command-line programs</h2>
<p class="sub">{s["programs"]} programs · {s["launches"]:,} timed runs · <a href="method/#cli">CLI scoring</a></p></div></div>
<section class="panel" id="versus-panel">
<div class="panel-head">
<div><h2>CLI comparison</h2><p class="sub" id="versus-note"></p></div>
<div class="kit" id="versus-tools"></div>
</div>
<div class="pick" id="versus-pick"></div>
<div class="duo" id="versus-rows"></div>
<p class="sub more"><a id="versus-more" href="compare/">Compare programs and source code</a></p>
</section>
</section>
<section class="panel" id="frontier-panel" tabindex="-1">
<div class="panel-head">
<div><h2><span id="frontier-title"></span></h2><p class="sub" id="frontier-note"></p></div>
</div>
<div class="toolbar">
<label class="select named"><span>Vertical</span><select id="axis-y"></select></label>
<label class="select named"><span>Horizontal</span><select id="axis-x"></select></label>
<div class="select named"><span>Frontier</span><div class="seg" id="front-mode" role="tablist" aria-label="Frontier"></div></div>
<div id="frontier-select"></div>
<div class="kit" id="frontier-tools"></div>
</div>
<div id="frontier" class="plot"></div>
<div id="frontier-list"></div>
<a class="sub" href="#pareto">Back to Pareto charts</a>
</section>
<section class="notes">
<details id="not-measured"><summary>Why we left out {len(self.data["excluded"])} languages from agentlanguages.dev</summary><div id="excluded"></div></details>
</section>
"""
        applications = {role: {n: r["matched"] for n, r in host["rows"].items()}
                        for role, host in self.data["development"]["hosts"].items()}
        inline = dict(langs=self.data["langs"], summary=s, agentic=study, categories=CATEGORIES, replays=applications, families=list(self.data["families"]),
                      programs=self.data["programs"], excluded=self.data["excluded"])
        return self.shell(
            title=f"Overall leaderboard v{s['studyVersion']} | Agentic Language Index · Edition {s['edition']}",
            description=f"Compare build times, runtime, memory, source tokens and compiler checks across {s['languages']} languages. See which tests each score includes.",
            body=body, depth=0, page="home", scripts=("shot.js", "weights.js", "home.js", "overall.js"), inline=inline)

    def workflow_panel(self, detail=False):
        if not self.data["development"]:
            return ""
        href = "#scoring" if detail else "development/#scoring"
        return f"""
<section class="panel workflow" id="workflow">
<div class="panel-head"><div><h2>Application measurements</h2></div></div>
<div class="toolbar">
<div class="seg" id="work-view" role="tablist" aria-label="Results"></div>
<label class="select named" id="runtime-control" hidden><span>Measure</span><select id="runtime-measure"><option>Elapsed time</option><option>CPU time</option><option>Peak RSS</option></select></label>
<a class="sub" href="{href}">How scoring works</a></div>
<p class="sub" id="work-note" aria-live="polite"></p>
<div class="study-scroll" tabindex="0" role="region" aria-label="Development results">
<table class="board study-table trials" id="work-results"><thead></thead><tbody></tbody></table></div>
<p class="sub more" id="work-coverage"></p></section>"""

    def development(self):
        s, dev = self.data["summary"], self.data["development"]
        source = f'{REPO}/tree/master/evaluation/matched/development'
        raw = f'../data/development/{s["edition"]}.json.gz'
        builds = f'../data/builds/{s["edition"]}.json'
        rubric = (SITE / "development.html").read_text()
        rubric = rubric.replace("{{source}}", source).replace("{{raw}}", raw).replace("{{builds}}", builds)
        body = f"""
<section class="intro small">
<h1>Builds and edits</h1>
<p class="lede">We timed clean builds, rebuilds after an edit and two edits running in parallel. Each test ends when the program returns the right answer.</p>
<p class="meta"><span>Edition {s["edition"]}</span><span>{self.snapshot()}</span>
<span>{len(dev["counts"])} languages in the application tests</span></p>
</section>{self.workflow_panel(True)}
<section id="builds" class="panel workflow">
<div class="panel-head"><div><h2>CLI build costs</h2>
<p class="sub">{s["languages"]} languages · {s["programs"]} programs per suite</p></div>
<label class="search inline"><span class="sr">Filter builds</span><input type="search" id="filter-builds" placeholder="Filter languages"></label></div>
<p class="sub">We timed each release build on its own. CPU time includes child processes the build waited for. Peak RSS is the highest memory use of any one process.</p>
<p class="sub">The <a href="../method/#overall">overall score</a> uses the estimated cost of one build plus one pass through the tests. N/A means the language skips compilation or a separate build server hid the cost.</p>
<div class="study-scroll builds" tabindex="0" role="region" aria-label="Build costs">
<table class="board study-table trials" id="build-results"><thead></thead><tbody></tbody></table></div>
</section>{rubric}"""
        return self.shell(title="Development | Agentic Language Index",
                          description="Compare edit cycles, parallel builds, diagnostics and application costs.",
                          body=body, depth=1, page="development", path="development/", scripts=("development.js",),
                          inline=dict(langs=self.data["langs"], development=dev, summary=s))

    def components(self, row=None):
        study = self.data["agentic"]
        sections = []
        for group, keys in study["groups"].items():
            weight = sum(study["weights"][key] for key in keys)
            score = f' · {row["groups"][group]["score"]:.2f}' if row else ""
            entries = []
            for key in keys:
                label, share = E(study["labels"][key]), study["weights"][key]
                points = ""
                if row:
                    value = row["parts"][key]
                    points = '<b class="unset">N/A</b>' if value is None else f'<b>{value:.2f}</b>'
                entries.append(f'<div><dt>{label}</dt><dd>{share}%{points}</dd></div>')
            sections.append(f'<section><h3>{CATEGORIES[group]}{score}</h3><p class="sub">{weight}% of overall score</p>'
                            f'<dl>{"".join(entries)}</dl></section>')
        return f'<div class="parts">{"".join(sections)}</div>'

    def breakdown(self, name):
        study = self.data["agentic"]
        row = {**study["hosts"]["workstation"][name], **ranking(study)[name]}
        best, worst = row["possibleRank"]
        limits = "" if row["low"] == row["high"] else f"""
<p class="sub">Score range {row["low"]:.2f} to {row["high"]:.2f} · Possible rank #{best} to #{worst}</p>
<p class="sub">Missing tests get half credit. The range shows how the score changes with zero or full credit.</p>"""
        peak = "CPU and memory unknown" if row["partial"] else (
            f'{row["pair"][1]:,.2f} ms CPU · {row["pairCores"]:.2f} cores · {row["pair"][2] / 1024:,.2f} MiB peak')
        probe = row["probe"]
        verdict = "rejected" if probe["rejected"] else "accepted"
        at = "identified the line" if probe["located"] else "did not identify the line"
        symbol = "named the symbol" if probe["identifier"] else "omitted the symbol"
        diagnostic = f'The message {at} and {symbol}.' if probe["rejected"] else ""
        return f"""
<section class="panel scorecard" id="overall">
<div class="panel-head"><div><h2>Overall score {row["score"]:.2f}</h2>
<p class="sub">{row["coverage"]:.1f}% measured · {E(row["version"])}</p>{limits}</div>
<a class="sub" href="../../method/#overall">Scoring method v{study["version"]}</a></div>
{self.components(row)}
<p class="sub">Clean build and test {row["clean"][0]:,.2f} ms · Parallel builds {row["pair"][0]:,.2f} ms · {peak}</p>
<p class="sub">Broken edit {verdict} at {probe["stage"]} in {probe["cost"][0]:,.2f} ms. {diagnostic}</p>
</section>"""

    def changes(self, name, slug):
        study = self.data["agentic"]
        rows = []
        item = study["hosts"]["workstation"][name]
        for task, title in study["workloads"].items():
            wall, cpu, rss = item["runs"][task]
            rows.append(f'<tr><th><a href="../../programs/?p={task}&amp;l={slug}">{E(title)}</a></th>'
                        f'<td class="num">{wall:,.3f}</td><td class="num">{cpu:,.3f}</td>'
                        f'<td class="num">{rss:,.0f}</td></tr>')
        tokens = study["hosts"]["workstation"][name]["tokens"]
        counts = " · ".join(f"{label} {n:,}" for label, n in zip(publish.ENCODINGS, tokens, strict=True))
        return f"""
<section class="panel"><div class="panel-head"><div><h2>New programs</h2>
<p class="sub">Median of {study["repeats"]} launches after warmup, before editing.</p></div>
<a class="btn" href="../../sources/changes/{slug}.zip" download>Download all revisions</a></div>
<div class="study-scroll" role="region" tabindex="0" aria-label="New program costs">
<table class="plain"><thead><tr><th>Program</th><th class="num">Time (ms)</th>
<th class="num">CPU (ms)</th><th class="num">Peak (KiB)</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>
<p class="sub">Full CLI source including the driver · {counts} tokens</p></section>"""

    def language(self, name):
        d = self.data["details"][name]
        row, info, s = d["row"], d["info"], self.data["summary"]
        links = "".join(
            f'<a class="btn" href="{E(url)}" rel="noopener">{label}</a>'
            for label, url in (("Website", info["site"]), ("Source code", info["source"])) if url
        )
        facts = [("Version", row["v"]), ("License", info["license"]), ("Measured as", info["impl"] if info["impl"].lower() != name.lower() else None)]
        if row.get("build"):
            elapsed, cpu, peak = row["build"]
            facts.append(("Suite build", f"{elapsed:,.2f} ms"))
            if not row["overall"]["partial"]:
                facts.extend([("Build CPU", f"{cpu:,.2f} ms"), ("Build peak", f"{peak / 1024:,.2f} MiB")])
        else:
            facts.append(("Suite build", "No separate step"))
        chips = "".join(f"<div><dt>{k}</dt><dd>{E(str(v))}</dd></div>" for k, v in facts if v)
        note = f'<p class="note">{E(info["note"])}</p>' if info["note"] else ""
        order = sorted(self.data["langs"], key=lambda r: (r["overall"]["rank"], r["n"]))
        at = next(i for i, r in enumerate(order) if r["n"] == name)
        prev = order[at - 1] if at else None
        nxt = order[at + 1] if at + 1 < len(order) else None
        pager = "".join(
            f'<a class="{cls}" href="../{r["s"]}/"><small>{label} · #{r["overall"]["rank"]}</small><span>{E(r["n"])}</span></a>' if r else "<span></span>"
            for cls, label, r in (("prev", "Ahead", prev), ("next", "Behind", nxt))
        )
        body = f"""
<nav class="crumbs" aria-label="Breadcrumb"><a href="../../">Leaderboard</a><span>/</span><span>{E(name)}</span></nav>
<section class="card hero">
<div class="id">
<img class="logo xl" src="../../logos/{E(row["g"])}" alt="" width="64" height="64">
<div><h1>{E(name)}</h1><p class="rank">Overall #{row["overall"]["rank"]} of {s["languages"]}</p></div>
</div>
<dl class="facts">{chips}</dl>
<div class="actions">{links}<a class="btn" href="../../sources/{row["s"]}.zip" download>Download {s["programs"]} CLI programs</a><a class="btn ghost" href="../../compare/?a={row["s"]}">Compare</a></div>
{note}
</section>
{self.breakdown(name)}
{self.changes(name, row["s"])}
<section class="intro small" id="cli"><h2>Classic CLI results</h2></section>
<section class="tiles" id="tiles"></section>
<section class="panel">
<div class="panel-head"><div><h2>CLI scores by program family</h2><p class="sub">The dashed line marks C at 50 points.</p></div></div>
<div id="families" class="families"></div>
</section>
<section class="panel">
<div class="panel-head">
<div><h2>All {s["programs"]} programs</h2><p class="sub">Select a program to read its source. Green marks a win over C.</p></div>
<div class="controls"><label class="search inline"><span class="sr">Filter programs</span><input id="pfilter" type="search" placeholder="Filter programs" autocomplete="off" spellcheck="false"></label></div>
</div>
<div class="table-wrap"><table class="board programs" id="programs"><thead></thead><tbody></tbody></table></div>
</section>
<section class="panel" id="run">
<div class="panel-head"><div><h2>Build and run commands</h2></div></div>
<div id="commands"></div>
</section>
<nav class="pager" aria-label="Neighbours in the ranking">{pager}</nav>
"""
        inline = dict(lang=row, info=info, tasks=d["tasks"], families=d["families"], programs=self.data["programs"],
                      summary=dict(languages=s["languages"], programs=s["programs"]),
                      c=next(r for r in order if r["n"] == "C"))
        return self.shell(
            title=f"{name} · Overall #{row['overall']['rank']} · Agentic Language Index",
            description=f"See {name} build costs, score coverage, execution and development checks.",
            body=body, depth=2, page="language", scripts=("language.js",), inline=inline, path=f"languages/{row['s']}/")

    def compare(self):
        body = """
<section class="intro small"><h1>Compare languages</h1><p class="lede">Green marks a win. If the score ranges overlap, the overall result is uncertain.</p></section>
<section class="pick" id="pick"></section>
<table class="plain duel" id="duel"></table>
<p class="sub">Clean and parallel builds use the new programs. The CLI estimate includes one build and one launch per program. Classic CLI scores average points across programs. Speed gives elapsed and CPU time equal weight. <a href="../method/#overall">How scoring works</a></p>
<section class="panel">
<div class="panel-head"><div><h2>CLI scores by program family</h2><p class="sub">The dashed line marks C at 50 points.</p></div><div class="keys" id="duel-key"></div></div>
<div id="duel-families" class="families two"></div>
</section>
<section class="panel">
<div class="panel-head">
<div><h2>Source comparison</h2><p class="sub" id="code-note"></p></div>
<div class="controls"><label class="select"><span class="sr">Program</span><select id="program"></select></label></div>
</div>
<div class="code-pair" id="code-pair"></div>
</section>
"""
        inline = dict(langs=self.data["langs"], programs=self.data["programs"], families=list(self.data["families"]))
        return self.shell(title="Compare two languages · Agentic Language Index",
                          description="Put two languages side by side: scores, every kind of program, and the same program's code in both.",
                          body=body, depth=1, page="compare", scripts=("compare.js",), inline=inline, path="compare/")

    def programs(self):
        s = self.data["summary"]
        study = self.data["agentic"]
        additions = [dict(id=k, title=k.replace("_", " ").capitalize(), does=title, fresh=True)
                     for k, title in study["workloads"].items()]
        families = {"New programs": list(study["workloads"]), **self.data["families"]}
        body = f"""
<section class="intro small"><h1>{s["shared"]} shared programs</h1><p class="lede">Pick one of the {len(additions)} new programs or {s["programs"]} Classic CLI programs to compare results and read the source.</p></section>
<section class="split">
<aside class="side" id="program-list" aria-label="Programs"></aside>
<div class="main">
<section class="panel flush">
<div class="panel-head">
<div><h2 id="program-title"></h2><p class="sub" id="program-does"></p></div>
<div class="seg" id="program-measure" role="tablist" aria-label="Measure"></div>
</div>
<div class="scroller" id="program-chart" tabindex="0"></div>
</section>
<section class="panel">
<div class="panel-head">
<div><h2>Code</h2><p class="sub" id="program-code-note"></p></div>
<div class="controls" id="program-lang"></div>
</div>
<div id="program-code"></div>
</section>
</div>
</section>
"""
        inline = dict(langs=self.data["langs"], programs=additions + self.data["programs"], families=families)
        return self.shell(title=f"The {s['shared']} programs · Agentic Language Index",
                          description=f"The {s['shared']} shared programs behind the Agentic Language Index, with every language's result and code.",
                          body=body, depth=1, page="programs", scripts=("programs.js",), inline=inline, path="programs/")

    def submit(self):
        s = self.data["summary"]
        text = (SITE / "submit.html").read_text()
        values = dict(programs=s["programs"], answers=f"{s['programs'] * s['batch']:,}", repo=REPO,
                      issue=REPO + "/issues/new?template=language.yml")
        body = re.sub(r"\{\{(\w+)\}\}", lambda m: str(values[m[1]]), text)
        return self.shell(title="Add a language · Agentic Language Index",
                          description="Suggest a language for the Agentic Language Index, or port it yourself with a working starter and a check for all its answers.",
                          body=body, depth=1, page="submit", path="submit/")

    def missing(self):
        body = """
<section class="intro"><h1>Page not found</h1><p class="lede">Find a language by name or browse the leaderboard.</p>
<p class="meta"><a class="btn" href="/">Open the leaderboard</a></p></section>
"""
        return self.shell(title="Not found · Agentic Language Index", description="This page does not exist.", body=body, depth=None, page="")

    def leads(self):
        """How far the first two are apart on each measure, with their real values."""
        measures = [("run time", 0, "ms"), ("startup", None, "ms"), ("processor time", 1, "ms"), ("memory", 2, "KiB"), ("tokens", 3, "")]
        parts = []
        for label, column, unit in measures:
            values = {row["n"]: row["st"] if column is None else row["m"][column] for row in self.data["langs"]}
            if None in values.values():
                continue
            first, second = sorted(values, key=values.get)[:2]
            gap = 100 * (values[second] / values[first] - 1)
            unit = f" {unit}" if unit else ""
            parts.append(f"<li>{label.capitalize()}: {E(first)} {values[first]:g}{unit}, then {E(second)} {values[second]:g}{unit}, {gap:.1f}% more</li>")
        return "".join(parts)

    def moved(self):
        """What the current edition updated, from the table in its own notes."""
        number = self.data["summary"]["edition"]
        notes = (ROOT / f"evaluation/matched/edition{number}.md").read_text()
        table = notes.partition("<!-- updated entries -->")[2].partition("<!-- end -->")[0]
        listed_in_notes = [line.split("|")[1].strip() for line in table.splitlines() if line.startswith("| ")][1:]
        names = sorted(set(listed_in_notes) | set(self.data["summary"]["versionChanges"]))
        if not names:
            return ""
        listed = ", ".join(E(n) for n in names[:-1]) + (" and " if len(names) > 1 else "") + E(names[-1])
        link = f'<a href="{REPO}/blob/master/evaluation/matched/edition{number}.md">edition {number} notes</a>'
        return f"<p>Edition {number} updates {listed}. See the {link} for details.</p>"

    def method(self):
        s = self.data["summary"]
        text = (SITE / "method.html").read_text()
        risks = ", ".join(r.replace("_", " ").replace("5pct", "5%").replace("cpu", "CPU").replace("gpu", "GPU").replace("io ", "I/O ")
                          for r in s["risks"]) or "nothing unusual"
        history = "".join(
            f'<tr><td>{h["edition"]}</td><td>{h["finished"]}</td><td class="num">{h["languages"]}</td>'
            f'<td><a href="../data/runs/{h["file"]}">trials</a></td><td class="hash">{h["sha256"][:16]}</td></tr>'
            for h in s["history"]
        )
        groups = {}
        for entry in self.data["excluded"]:
            groups.setdefault(entry["group"], []).append(entry)
        excluded = "".join(
            f'<h3>{E(group.capitalize())} · {len(items)}</h3><ul class="reasons">' + "".join(
                f'<li><a href="{E(e["url"])}" rel="noopener">{E(e["name"])}</a><span>{E(e["reason"])}</span></li>' for e in items
            ) + "</ul>"
            for group, items in groups.items()
        )
        volume = ""
        if s.get("volume"):
            skipped = " ".join(f"{E(n)} {E(why)}." for n, why in s["volume"]["skipped"].items())
            volume = f"<li>A separate check runs 24 programs with 8 times the input. {skipped}</li>\n"
        study = self.data["agentic"]
        raw = " · ".join(f'<a href="../data/changes/{s["edition"]}/{role}.json.gz">{study["devices"][role]} trials</a> · '
                         f'<a href="../data/changes/{s["edition"]}/feedback-{role}.json.gz">Broken edits</a>'
                         for role in study["hosts"])
        values = dict(languages=s["languages"], programs=s["programs"], families=s["families"], edition=s["edition"],
                      date=s["date"], launches=f"{s['launches']:,}", outputs=f"{s['launches'] * s['batch']:,}",
                      version=study["version"], weights=self.components(), changes=raw, fresh=len(study["workloads"]), cases=study["cases"],
                      repeats=study["repeats"], apps=len(self.data["development"]["counts"]), extra=f'{s["extra"]:,}',
                      workloads="".join(f"<li>{E(title)}</li>" for title in study["workloads"].values()),
                      cpu=E(s["cpu"]), risks=E(risks), history=history, excluded=excluded, count=len(self.data["excluded"]),
                      batch=s["batch"], repo=REPO, leads=self.leads(), moved=self.moved(), volume=volume, revision=s["revision"][:12],
                      kit=len(kit_names()), origin=ORIGIN, run=s["run"])
        body = re.sub(r"\{\{(\w+)\}\}", lambda m: str(values[m[1]]), text)
        return self.shell(title="Method · Agentic Language Index",
                          description="How the Agentic Language Index measures and scores languages, what it leaves out, and how to run it yourself.",
                          body=body, depth=1, page="method", path="method/")


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        content = content.encode()
    path.write_bytes(content)


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def main():
    import zipfile
    data = study()
    if DIST.exists():
        shutil.rmtree(DIST)
    for path in SITE.rglob("*"):
        if path.is_file() and path.name not in ("method.html", "submit.html", "development.html", "README.md"):
            write(DIST / path.relative_to(SITE), path.read_bytes())
    b = Builder(data)
    write(DIST / "index.html", b.home())
    write(DIST / "development/index.html", b.development())
    from evaluation.matched.development import bundle
    from evaluation.matched.changes import device, feedback
    bundle.pack(DIST / "development/runner.zip")
    device.pack(DIST / "development/overall.zip", data["summary"]["edition"], data["agentic"]["seed"])
    write(DIST / "data/overall.json", compact(data["agentic"]))
    for role in data["agentic"]["hosts"]:
        for prefix in ("", "feedback-"):
            path = Path("data/changes") / str(data["summary"]["edition"]) / f"{prefix}{role}.json.gz"
            write(DIST / path, path.read_bytes())
    write(DIST / "data/development/index.json", compact(data["development"]))
    for name, suffix in (("development", "json.gz"), ("builds", "json")):
        source = Path("data") / name / f'{data["summary"]["edition"]}.{suffix}'
        write(DIST / source, source.read_bytes())
    write(DIST / "compare/index.html", b.compare())
    write(DIST / "programs/index.html", b.programs())
    write(DIST / "method/index.html", b.method())
    write(DIST / "404.html", b.missing())
    write(DIST / "submit/index.html", b.submit())
    installer = (ROOT / "tools/installer.py").read_text().replace("ORIGIN", ORIGIN)
    for name, mark in (("bench-kit.zip", "KIT_DIGEST"), ("bench-linux.zip", "NATIVE_DIGEST")):
        raw = (KIT / name).read_bytes()
        (DIST / name).write_bytes(raw)
        installer = installer.replace(mark, hashlib.sha256(raw).hexdigest())
    write(DIST / "bench.py", installer)
    write(DIST / "data/scopes.json", compact(data["scopes"]))
    write(DIST / "data/index.json", compact(dict(summary=data["summary"], languages=data["langs"],
                                                 programs=data["programs"], excluded=data["excluded"])))
    by_task = {p["id"]: {} for p in data["programs"]}
    for name, d in data["details"].items():
        slug = d["row"]["s"]
        write(DIST / f"languages/{slug}/index.html", b.language(name))
        write(DIST / f"data/code/{slug}.json", compact(d["code"]))
        original = d["changes"][str(data["agentic"]["thresholds"][0])]
        _, edit = feedback.change(name, original)
        file = edit["file"]
        write(DIST / f"data/code/changes/{slug}.json", compact(dict(file=file, text=original[file])))
        changes = {f"{limit}/{file}": text for limit, files in d["changes"].items() for file, text in files.items()}
        for path, records in ((f"sources/{slug}.zip", d["sources"]), (f"sources/changes/{slug}.zip", changes)):
            archive = DIST / path
            archive.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
                for file, text in sorted(records.items()):
                    info = zipfile.ZipInfo(f"{slug}/{file}")
                    info.create_system = 3
                    info.compress_type = zipfile.ZIP_DEFLATED
                    z.writestr(info, text)
        for task, code in d["code"].items():
            by_task[task][slug] = code
    for task, codes in by_task.items():
        write(DIST / f"data/program/{task}.json", compact(codes))
    runs = publish.RUNS
    for folder in ("startup", "checks"):
        path = Path("data") / folder / data["summary"]["run"]
        write(DIST / path, path.read_bytes())
    for h in data["summary"]["history"]:
        write(DIST / "data/runs" / h["file"], (runs / h["file"]).read_bytes())
    pages_made = sum(1 for _ in DIST.rglob("index.html"))
    size = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())
    print(f"built {pages_made} pages, {size / 1e6:.1f} MB in {DIST}")


if __name__ == "__main__":
    main()
