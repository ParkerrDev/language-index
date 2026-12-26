"""Take the matched study from one published edition to the next.

python3 -m evaluation.matched.edition open              freeze the measured edition and start the next
python3 -m evaluation.matched.edition notes             refresh the table of updated entries and the counts
python3 -m evaluation.matched.edition build ROOT        build and check every entry, in the sandbox
python3 -m evaluation.matched.edition collect ROOT CPU  time everything, about two hours

open must run before any port or toolchain changes. It compares the current files with the ones
the last edition measured and stops if they differ. build can be repeated: it keeps finished
entries and builds the rest. collect runs from a copy of the harness, so later edits cannot
reach it. The two directories next to ROOT, entries.json and harness, belong to these steps.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import traceback

from . import fire, functional_build, koru, omega, ports, run, startup, toolchains, upstream

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
START, END = "<!-- updated entries -->", "<!-- end -->"
NOTES = """# Matched CLI study, edition {new}

Move every entry with a newer release since [edition {old}](edition{old}.md) to that release.
Keep the same 96 programs, 24 families, scoring, startup samples and memory method.
Build every executable fresh, recheck it and collect fresh trials for all entries.

Edition {old} joins the earlier editions in [frozen.json.gz](frozen.json.gz), with the
[version rule](edition11.md#version-rule) unchanged.

## Updated entries

{start}
{end}
"""


def newest():
    found = [p for folder in ("docs/matched-runs", "data/runs") for p in (REPO / folder).glob("*.json.gz")]
    return json.loads(gzip.decompress(max(found, key=lambda p: p.name).read_bytes()))


def begin():
    """Store what the last edition measured, then move to the next number."""
    old = run.EDITION
    data = newest()
    protocol = run.protocol(old)
    if data["protocol"] != protocol:
        raise SystemExit(f"the current files are not the ones edition {old} measured")
    named = {*ports.CATALOGUE, "Alien", "Fire", "Gig", "Koru", "Omega"}
    path = run.FROZEN_PATH
    frozen = json.loads(gzip.decompress(path.read_bytes()))
    field = list(run.field_for(old))
    frozen[str(old)] = dict(
        field=field,
        plans={name: toolchains.plan(name, old) for name in field},
        protocol=protocol,
        revisions={name: port.REVISION for name, port in ports.CATALOGUE.items() if name in field},
        versions={name: data["entries"][name]["version"] for name in field if name in named},
    )
    path.write_bytes(gzip.compress(json.dumps(frozen, separators=(",", ":")).encode(), mtime=0))
    file = HERE / "run.py"
    text = file.read_text()
    for name, before, after in (("EDITION", old, old + 1), ("FROZEN_LAST", old - 1, old)):
        text, count = re.subn(rf"^{name} = {before}\b", f"{name} = {after}", text, flags=re.M)
        if count != 1:
            raise SystemExit(f"run.py does not set {name} = {before}")
    file.write_text(text)
    readme = HERE / "README.md"
    link = "[edition {0} field](edition{0}.md)"
    readme.write_text(readme.read_text().replace(link.format(old), link.format(old + 1)))
    notes = HERE / f"edition{old + 1}.md"
    if not notes.exists():
        notes.write_text(NOTES.format(new=old + 1, old=old, start=START, end=END))
    print(f"froze edition {old} with {len(field)} entries, edition {old + 1} is open")


def updates():
    """Name, old version, new version and revision of every entry that moved."""
    previous = run.frozen(run.FROZEN_LAST)
    before = previous["versions"]
    revisions = previous.get("revisions", {})
    native = dict(
        Alien=(functional_build.LABEL, functional_build.ALIEN),
        Fire=(f"Fire {fire.VERSION} (native, system dialect)", f"v{fire.VERSION}"),
        Gig=(functional_build.GIG_LABEL, functional_build.GIG),
        Koru=(koru.LABEL, koru.COMMIT),
        Omega=(omega.LABEL, omega.SHORT_COMMIT),
    )
    for name in sorted({*ports.CATALOGUE, *native} & set(run.LANGS), key=str.lower):
        if name in native:
            new, rev = native[name]
        else:
            module = ports.CATALOGUE[name]
            new, rev = f"{name} {module.VERSION}", module.REVISION
        if name not in before:
            continue
        old = before[name]
        if old == new:
            # Some compilers keep the same version across upstream commits.
            prior = revisions.get(name)
            if not prior or prior == rev:
                continue
            old, new = f"{old} ({prior[:9]})", f"{new} ({rev[:9]})"
        yield name, old.removeprefix(name + " "), new.removeprefix(name + " "), rev


def counts():
    """Bring every number in README.md that follows from the size of the field up to date."""
    n = len(run.LANGS)
    pairs, launches = n * (n - 1) // 2, n * 96 * 2 * 4
    path = HERE / "README.md"
    text = path.read_text()
    for phrase, *values in (
        ("run all # with this command", n),
        ("Each of the # implementations", n),
        ("compares all # unordered pairs", pairs),
        ("The study has # timed launches and # checked", launches, launches * 160),
        ("across the # elapsed comparisons", n - 1),
        ("including all # ranks, # decisions, sign counts and # numerical estimates", n, n - 1, 9 * (n - 1)),
        ("checks all # exploratory pairs", pairs),
    ):
        text, found = re.subn(phrase.replace("#", r"[\d,]*\d"), re.sub("#", "{:,}", phrase).format(*values), text)
        if found != 1:
            raise SystemExit(f"README.md has {found} places for: {phrase}")
    path.write_text(text)


def notes():
    path = HERE / f"edition{run.EDITION}.md"
    text = path.read_text()
    last = run.FROZEN_LAST
    rows = [f"| Entry | Edition {last} | Edition {run.EDITION} | Revision |", "|---|---|---|---|"]
    rows += [f"| {name} | {old} | {new} | {rev[:12] if re.fullmatch("[0-9a-f]{40}", rev) else rev.split(", archive")[0]} |" for name, old, new, rev in updates()]
    head, rest = text.split(START, 1)
    tail = rest.split(END, 1)[1]
    path.write_text(head + START + "\n" + "\n".join(rows) + "\n" + END + tail)
    counts()
    print(len(rows) - 2, "updated entries")


def one(root, name):
    os.environ.update(run.ENV)
    shutil.rmtree(root / run.LANGS[name], ignore_errors=True)
    try:
        return name, toolchains.build(root, name, run.EDITION)[0], None
    except Exception:
        return name, None, traceback.format_exc(limit=6)


def build(root, jobs):
    """Build all entries side by side, then check each one and its memory launch."""
    os.environ.update(run.ENV)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    out = root.parent / "entries.json"
    entries, failed = {}, {}
    if out.exists():
        entries = json.loads(out.read_text())[1]
    todo = [n for n in run.LANGS if n not in entries or not (root / run.LANGS[n]).exists()]
    root.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for job in as_completed([pool.submit(one, root, n) for n in todo]):
            name, info, error = job.result()
            if error:
                failed[name] = error
                print("FAILED", name, error, flush=True)
            else:
                entries[name] = info
                print(name, info["version"], info["artifact"][:12], flush=True)
            out.write_text(json.dumps([revision, entries]))
    if failed or set(entries) != set(run.LANGS):
        raise SystemExit(f"not built: {sorted(set(failed) | set(run.LANGS) ^ set(entries))}")
    out.write_text(json.dumps([revision, entries]))
    tools = startup.existing(root, entries)
    peak = run.launcher(root)
    _, task, _, order, args, wanted = next(run.schedule())
    for name in order:
        argv, options = toolchains.channel(name, args)
        run.resident(peak, [*tools[name][1], *argv], wanted, cwd=root / run.LANGS[name], **options)
    peak.unlink()
    print(f"built and checked {len(tools)} entries at {revision[:12]}")


def collect(root, cpu):
    """Speed and memory, then startup, then the extra answers. Runs inside the copied harness."""
    os.environ.update(run.ENV)
    revision, entries = json.loads((root.parent / "entries.json").read_text())
    if not list(root.glob("trial.json.gz")):
        run.collect(root, cpu, revision, startup.existing(root, entries))
    for step in ("startup", "correctness"):
        subprocess.run([sys.executable, "-Bu", "-m", f"evaluation.matched.{step}", root], check=True)
    print("complete", flush=True)


def boxed(action, root, extra):
    """Run build or collect in the update sandbox, without the home folder or a network."""
    work = root.parent
    work.mkdir(parents=True, exist_ok=True)
    source = REPO
    if action == "collect":
        source = work / "harness"
        if not source.exists():
            subprocess.run(["git", "clone", "-q", "--no-hardlinks", "--depth", "1", f"file://{REPO}", source], check=True)
            shutil.copy2(REPO / "metal", source / "metal")
    box = upstream.sandbox(work, offline=True, scratch=action == "build")
    command = [sys.executable, "-Bu", "-m", "evaluation.matched.edition", action, str(root), *extra, "--inside"]
    return subprocess.run([*box, "--setenv", "PYTHONPATH", ".", "--chdir", str(source), *command]).returncode


def main():
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("action", choices=("open", "notes", "build", "collect"))
    cli.add_argument("root", nargs="?", type=Path)
    cli.add_argument("cpu", nargs="?", type=int)
    cli.add_argument("--jobs", type=int, default=8)
    cli.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    opt = cli.parse_args()
    if opt.action in ("open", "notes"):
        return begin() if opt.action == "open" else notes()
    if not opt.root or (opt.action == "collect" and opt.cpu is None):
        cli.error("name the build folder" + (" and a CPU" if opt.action == "collect" else ""))
    root = opt.root.absolute()
    if opt.inside:
        return build(root, opt.jobs) if opt.action == "build" else collect(root, opt.cpu)
    return boxed(opt.action, root, [str(opt.cpu)] if opt.action == "collect" else ["--jobs", str(opt.jobs)])


if __name__ == "__main__":
    sys.exit(main())
