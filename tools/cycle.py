"""Take the index from "something has a newer release" to a checked new edition.

python3 tools/cycle.py updates   list newer releases, about ten seconds
python3 tools/cycle.py run       install them, build, time, score and check a new edition
python3 tools/cycle.py publish   commit, push and deploy the edition that run prepared
python3 tools/cycle.py status    show how far the current edition is
python3 tools/cycle.py schedule  run every Sunday at 03:00 through a systemd user timer

run stops before anything is public, unless LANGUAGE_INDEX_PUBLISH=1 is set. Every finished step
leaves a mark, so a run that stopped continues where it was. A failed step names its log.

The settings come from ~/.config/language-index/env.sh, a shell file that says where this machine
keeps the compilers. It must set METAL_CHECKOUT, a clean clone of metal-lang on master, because
the harness is developed there and copied here.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile

INDEX = Path(__file__).resolve().parent.parent
SETTINGS = Path.home() / ".config/language-index/env.sh"
STATE = Path.home() / ".local/state/language-index"
AUTHOR = ["-c", "user.name=ParkerrDev", "-c", "user.email=114211845+ParkerrDev@users.noreply.github.com"]
METAL_HOSTS = [f"{www}{name}" for name in ("metal-lang.org", "metal-lang.com", "slop-lang.org") for www in ("", "www.")]
TITLE = "measure every language as edition"
PUBLIC = {
    "metal": ("evaluation/", "docs/", "bench/", "tests/", "README.md"),
    "index": ("evaluation/", "data/", "site/", "kit/", "meta/", "tools/", "README.md", "CONTRIBUTING.md", "AGENTS.md", "Makefile"),
}


def settings():
    text = subprocess.run(["bash", "-c", '. "$1" && env -0', "-", SETTINGS], capture_output=True, check=True).stdout
    env = dict(item.split("=", 1) for item in text.decode().split("\0") if "=" in item)
    return {**env, "PYTHONPATH": ".", "PYTHONDONTWRITEBYTECODE": "1"}


ENV = settings()
METAL = Path(ENV["METAL_CHECKOUT"]).resolve(strict=True)
PYTHON = str(METAL / ".venv/bin/python")
CPUS = ENV.get("LANGUAGE_INDEX_CPUS", "27,28")


def output(*args, cwd=METAL):
    return subprocess.run([str(a) for a in args], cwd=cwd, env=ENV, capture_output=True, text=True, check=True).stdout.strip()


def edition():
    return int(re.search(r"^EDITION = (\d+)", (METAL / "evaluation/matched/run.py").read_text(), re.M)[1])


def measured():
    """The edition the public archives end with."""
    newest = output("git", "show", "origin/master:evaluation/matched/run.py", cwd=INDEX)
    return int(re.search(r"^EDITION = (\d+)", newest, re.M)[1])


def folder():
    path = STATE / f"edition-{edition()}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sh(name, *args, cwd=METAL):
    """Run one command with its own log. Returns the log's text."""
    log = folder() / f"{name}.log"
    with log.open("wb") as out:
        done = subprocess.run([str(a) for a in args], cwd=cwd, env=ENV, stdin=subprocess.DEVNULL, stdout=out, stderr=out)
    text = log.read_text(errors="replace")
    if done.returncode:
        print("\n".join(text.splitlines()[-12:]))
        raise SystemExit(f"{name} failed, see {log}")
    return text


def python(name, module, *args):
    return sh(name, "nice", "-n", "10", PYTHON, "-B", "-m", f"evaluation.matched.{module}", *args)


def together(jobs):
    """Independent checks side by side. Every one runs, then the failures are named."""
    def one(job):
        try:
            sh(*job)
        except SystemExit as error:
            return str(error)

    with ThreadPoolExecutor(6) as pool:
        failed = [e for e in pool.map(one, jobs) if e]
    if failed:
        raise SystemExit("\n".join(failed))


def clean(repo):
    if output("git", "status", "--porcelain", cwd=repo):
        raise SystemExit(f"{repo} has uncommitted changes")
    if output("git", "branch", "--show-current", cwd=repo) != "master":
        raise SystemExit(f"{repo} is not on master")
    output("git", "pull", "-q", "--ff-only", "origin", "master", cwd=repo)


# Steps ---------------------------------------------------------------------


def install():
    python("install", "upstream", "install")


def prepare():
    if "0 updated entries" in python("notes", "edition", "notes").splitlines():
        output("git", "checkout", "-q", "--", ".")
        output("git", "clean", "-q", "-f", "--", "evaluation/matched")
        raise SystemExit("no newer release passed its checks, so no new edition")
    python("tokens", "tokens")
    sh("design", PYTHON, "-B", "-m", "unittest", "evaluation.matched.test_report.Design")
    commit(METAL, "metal", f"prepare edition {edition()} with the newest releases")


def build():
    python("build", "edition", "build", folder() / "run/built")


def prove(work):
    """Replay both controls when the verification tools are available."""
    out = work / "proofs.json"
    if out.exists():
        return
    cbmc = ENV.get("CBMC") or shutil.which("cbmc", path=ENV["PATH"])
    if not cbmc:
        installed = list(Path.home().glob(".kani/kani-*/bin/cbmc"))
        if len(installed) == 1:
            cbmc = str(installed[0])
    if not cbmc or not shutil.which("kani", path=ENV["PATH"]):
        print("Proof tools unavailable. Leaving the optional evidence unmeasured.", flush=True)
        return
    text = sh("development-proof", "env", f"CBMC={cbmc}", PYTHON, "-B", "-m",
              "evaluation.matched.development.proof")
    temp = out.with_suffix(".partial")
    temp.write_text(json.dumps(json.loads(text)))
    temp.replace(out)


def development():
    """Collect native feedback costs separately. Never synthesize a missing host."""
    work = folder() / "development"
    work.mkdir(exist_ok=True)
    seed = work / "seed"
    if not seed.exists():
        seed.write_text(str(secrets.randbits(32)))
    prove(work)
    host = work / "workstation.json"
    if not host.exists():
        python("development", "development.boxed", work, seed.read_text().strip())
    args = ["--edition", str(edition()), "--workstation", host]
    for part in ("mac", "server", "proofs"):
        path = work / f"{part}.json"
        if path.exists():
            args.extend(["--" + part, path])
    python("development-check", "development.archive", *args, work / "results.json.gz")


def addition(old, new):
    """Keep published samples and scripts intact when another device comes online."""
    before, after = (json.loads(gzip.decompress(path.read_bytes())) for path in (old, new))
    prior, hosts = before.pop("hosts"), after.pop("hosts")
    if before != after or any(hosts.get(k) != v for k, v in prior.items()):
        raise SystemExit("an existing result or the study protocol changed")
    return hosts.keys() - prior.keys()


def changes():
    """The extra suite runs after both original collections, outside their clocks."""
    work = folder()
    seed = (work / "development/seed").read_text().strip()
    python("changes", "changes.adapters", work / "changes", work / "run/built/trial.json.gz", seed)
    python("feedback", "changes.feedback", work / "changes/changes.json.gz", work / "changes/feedback-workstation.json.gz")


def new_devices():
    """Stage additional portable records without replacing a published sample."""
    target = INDEX / f"data/changes/{edition()}"
    additions = {}
    hosts = ("workstation", "mac", "server")
    for role in (*hosts, *("feedback-" + key for key in hosts)):
        path = folder() / "changes" / ("changes.json.gz" if role == "workstation" else role + ".json.gz")
        if path.is_file():
            dest = target / (role + ".json.gz")
            if not dest.exists():
                additions[dest] = path
            elif path.read_bytes() != dest.read_bytes():
                raise SystemExit(f"refusing to overwrite {dest}")
    return additions


def import_devices(additions):
    for dest, path in additions.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)


def refresh():
    """Include late host measurements without re-running the CLI series."""
    if not (folder() / "prepare.done").exists():
        raise SystemExit("prepare an edition with make edition first")
    if edition() == measured():
        work = folder() / "development"
        if not (work / "workstation.json").is_file():
            raise SystemExit("the original workstation record is required")
        target = INDEX / f"data/development/{edition()}.json.gz"
        development()
        extra = work / "results.json.gz"
        added = new_devices()
        if not addition(target, extra) and not added:
            print("no new devices")
            return
        original = target.read_bytes()
        try:
            import_devices(added)
            shutil.copyfile(extra, target)
            sh("index-check", "make", "check", f"PYTHON={PYTHON}", cwd=INDEX)
        except BaseException:
            target.write_bytes(original)
            for dest in added:
                dest.unlink(missing_ok=True)
            raise
        print("New devices checked. Review the change before publishing the index.")
        return
    development()
    (folder() / "development.done").touch()
    if (folder() / "mirror.done").exists():
        (folder() / "mirror.done").unlink()
        mirror()
        (folder() / "mirror.done").touch()


def collect():
    """Pin the collector to the configured CPUs in a separate systemd unit."""
    cpu = CPUS.split(",")[-1]
    sh("collect", "systemd-run", "--user", "--quiet", "--wait", "--pipe", "--collect", "--unit=language-index-collect",
       f"--property=CPUAffinity={CPUS}", "--nice=19", f"--working-directory={METAL}",
       *(f"--setenv={k}={ENV[k]}" for k in passed()),
       PYTHON, "-Bu", "-m", "evaluation.matched.edition", "collect", folder() / "run/built", cpu)


def passed():
    text = SETTINGS.read_text()
    names = set(re.findall(r"\b([A-Z][A-Z0-9_]*)=", text)) & set(ENV)
    return sorted(names | {"PYTHONPATH", "PYTHONDONTWRITEBYTECODE"})


def score():
    built = folder() / "run/built"
    python("kit", "kit", built)
    python("import", "report", "--import-run", built / "trial.json.gz")
    sh("site", "make", "-j1", "site")


def verify():
    """Everything both repositories check before a release."""
    names = output(PYTHON, "-B", "-c", LIST_TESTS).split()
    parts = [names[i::4] for i in range(4)]
    contracts = Path(ENV["METAL_CONTRACT"])
    together([
        ("tests", PYTHON, "-B", "-m", "unittest", "evaluation.matched.test_report"),
        ("development-tests", PYTHON, "-B", "-m", "unittest", "evaluation.matched.development.test_study"),
        ("overall-tests", PYTHON, "-B", "-m", "unittest", "evaluation.matched.changes.test_overall"),
        ("replay", PYTHON, "-B", "-m", "evaluation.matched.replay"),
        ("lock", "sha256sum", "-c", "--quiet", "packaging/kern.lock"),
        ("lockfile", "sha256sum", "-c", "--quiet", "packaging/kern.lock.sha256"),
        ("ledger", PYTHON, "-m", "evaluation.ledger", "--check"),
        ("contract", PYTHON, "-m", "evaluation.contract"),
        ("contract-full", PYTHON, "-m", "evaluation.contract", "--full", contracts),
        ("tokens-check", PYTHON, "-m", "evaluation.matched.tokens", "--check"),
        *((f"bench{i}", PYTHON, "tests/benchmarks.py", *part) for i, part in enumerate(parts)),
    ])
    sh("site-check", "make", "-j1", "site-check")


LIST_TESTS = """import sys, unittest
sys.path[:0] = ["tests", "."]
import benchmarks
def walk(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite): yield from walk(t)
        else: yield type(t).__name__ + "." + t._testMethodName
print(*walk(unittest.defaultTestLoader.loadTestsFromModule(benchmarks)))"""


def mirror():
    """Copy the harness, archives and kit into this repository, rebuild it and check it."""
    sh("copy", "rsync", "-a", "--exclude=__pycache__", "--exclude=reports", f"{METAL}/evaluation/matched/", INDEX / "evaluation/matched/")
    shutil.copy2(METAL / "evaluation/observe/peak.c", INDEX / "evaluation/observe/")
    for source, target in (("runs", "runs"), ("startup", "startup"), ("checks", "checks")):
        for file in (METAL / f"docs/matched-{source}").glob("*.json.gz"):
            shutil.copy2(file, INDEX / "data" / target)
    costs = INDEX / "data/builds"
    costs.mkdir(exist_ok=True)
    shutil.copyfile(folder() / "run/builds.json", costs / f"{edition()}.json")
    trials = INDEX / "data/development"
    trials.mkdir(exist_ok=True)
    shutil.copyfile(folder() / "development/results.json.gz", trials / f"{edition()}.json.gz")
    import_devices(new_devices())
    readme = INDEX / "README.md"
    size = output(PYTHON, "-B", "-c", "from evaluation.matched.run import LANGS; print(len(LANGS))")
    readme.write_text(re.sub(r"^\d+ programming languages", f"{size} programming languages", readme.read_text(), flags=re.M))
    for kit in ("bench-kit.zip", "bench-linux.zip"):
        shutil.copy2(METAL / "docs" / kit, INDEX / "kit")
    sh("index-check", "make", "check", f"PYTHON={PYTHON}", cwd=INDEX)


STEPS = (install, prepare, development, build, collect, changes, score, verify, mirror)


# Publishing ----------------------------------------------------------------


def changed(repo):
    names = output("git", "diff", "--name-only", "HEAD", cwd=repo).splitlines()
    return sorted({*names, *output("git", "ls-files", "--others", "--exclude-standard", cwd=repo).splitlines()} - {""})


def commit(repo, kind, title, body=""):
    names = changed(repo)
    for name in names:
        file = repo / name
        if not name.startswith(PUBLIC[kind]) or "__pycache__" in name:
            raise SystemExit(f"unexpected change in {repo}: {name}")
        if file.is_file() and file.stat().st_size > 20_000_000:
            raise SystemExit(f"too large to commit: {name}")
    if names:
        subprocess.run(["git", "add", "-A", "--", *names], cwd=repo, check=True)
        subprocess.run(["git", *AUTHOR, "commit", "-q", "-m", title, *(["-m", body] if body else [])], cwd=repo, check=True)
    return names


def push(repo):
    output("git", "fetch", "-q", "origin", cwd=repo)
    output("git", "merge-base", "--is-ancestor", "origin/master", "HEAD", cwd=repo)
    output("git", "push", "-q", "origin", "HEAD:master", cwd=repo)
    if output("git", "ls-remote", "origin", "refs/heads/master", cwd=repo).split()[0] != output("git", "rev-parse", "HEAD", cwd=repo):
        raise SystemExit(f"{repo} did not reach GitHub")


def deploy_metal(since):
    """Deploy exactly what is on GitHub, then compare every changed file on every host."""
    with tempfile.TemporaryDirectory() as release:
        archive = subprocess.run(["git", "archive", "HEAD", "docs", "wrangler.jsonc"], cwd=METAL, capture_output=True, check=True).stdout
        subprocess.run(["tar", "-xC", release], input=archive, check=True)
        sh("deploy-metal", "npx", "wrangler", "deploy", cwd=release)
        files = [f for f in output("git", "diff", "--name-only", "--diff-filter=d", since, "HEAD", "--", "docs").splitlines()
                 if not f.endswith("README.md")]
        with ThreadPoolExecutor(6) as pool:
            wrong = [w for w in pool.map(lambda job: differs(Path(release), *job), [(h, f) for h in METAL_HOSTS for f in files]) if w]
    if wrong:
        raise SystemExit("the live site differs: " + ", ".join(wrong[:8]))


def differs(release, host, name):
    data = (release / name).read_bytes()
    url = f"https://{host}/" + name.removeprefix("docs/").removesuffix("index.html")
    if not name.endswith("html"):
        url += "?v=" + sha256(data).hexdigest()[:12]
    live = subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "120", url], capture_output=True)
    return None if live.stdout == data else f"{host}/{name}"


def publish():
    if not (folder() / "mirror.done").exists():
        raise SystemExit("this edition is not ready, use run first")
    number = edition()
    title = f"{TITLE} {number}"
    since = output("git", "rev-parse", "origin/master")
    commit(METAL, "metal", title)
    push(METAL)
    commit(INDEX, "index", title)
    push(INDEX)
    deploy_metal(since)
    sh("deploy-index", "npx", "wrangler", "deploy", cwd=INDEX)
    (folder() / "published.done").touch()
    say(f"Edition {number} is live")


# Commands ------------------------------------------------------------------


def say(text):
    print(text, flush=True)
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Language Index", "Language Index", text], stderr=subprocess.DEVNULL)


def updates():
    STATE.mkdir(parents=True, exist_ok=True)
    report = STATE / "updates.json"
    subprocess.run([PYTHON, "-B", "-m", "evaluation.matched.upstream", "--json", report], cwd=METAL, env=ENV)
    return [r["name"] for r in json.loads(report.read_text()) if r["state"] == "update"]


def contributions():
    """Bring harness changes merged here since the last edition into Metal, which the next mirror copies from."""
    last = output("git", "log", "-1", "--format=%H", f"--grep=^{TITLE}", cwd=INDEX)
    if not last:
        return
    # The publisher exists only here. Skip mirrored files already identical upstream.
    names = output("git", "diff", "--name-only", last, "HEAD", "--", "evaluation/matched",
                   ":(exclude)evaluation/matched/publish.py", cwd=INDEX).splitlines()
    pending = [n for n in names if not ((METAL / n).is_file() and (INDEX / n).is_file()
               and (METAL / n).read_bytes() == (INDEX / n).read_bytes())]
    if not pending:
        return
    patch = subprocess.run(["git", "diff", "--binary", last, "HEAD", "--", *pending], cwd=INDEX, capture_output=True, check=True).stdout
    if patch and subprocess.run(["git", "apply"], cwd=METAL, input=patch).returncode:
        raise SystemExit(f"changes merged here since {last[:9]} do not apply to {METAL}, bring them over by hand")


def begin():
    """Open the next edition when something is newer. False when there is nothing to do."""
    clean(METAL)
    clean(INDEX)
    newer = updates()
    if not newer:
        return False
    contributions()
    output(PYTHON, "-B", "-m", "evaluation.matched.edition", "open")
    return True


def run():
    if edition() == measured() and not begin():
        return say("Every language is at its newest version")
    for step in STEPS:
        mark = folder() / f"{step.__name__}.done"
        if mark.exists():
            continue
        print(f"{datetime.now():%H:%M} {step.__name__}", flush=True)
        try:
            step()
        except SystemExit as error:
            say(f"Stopped in {step.__name__}: {str(error).splitlines()[0]}")
            raise
        mark.touch()
    if ENV.get("LANGUAGE_INDEX_PUBLISH") == "1":
        return publish()
    say(f"Edition {edition()} is measured and checked. make publish puts it online")


def status():
    done = [s.__name__ for s in STEPS if (folder() / f"{s.__name__}.done").exists()]
    print(f"edition {edition()}, public edition {measured()}")
    for step in STEPS:
        print(f"  {'done' if step.__name__ in done else '    '}  {step.__name__}")


def schedule():
    units = Path.home() / ".config/systemd/user"
    units.mkdir(parents=True, exist_ok=True)
    (units / "language-index.service").write_text(
        "[Unit]\nDescription=Update and measure the Language Index\n\n[Service]\nType=oneshot\nNice=10\nTimeoutStartSec=8h\n"
        f"ExecStart={PYTHON} -B {INDEX}/tools/cycle.py run\n")
    (units / "language-index.timer").write_text(
        "[Unit]\nDescription=Update and measure the Language Index every week\n\n[Timer]\nOnCalendar=Sun 03:00\n\n[Install]\nWantedBy=timers.target\n")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", "language-index.timer"], check=True)
    print("Stop it with: systemctl --user disable --now language-index.timer")


COMMANDS = {f.__name__: f for f in (updates, run, publish, status, schedule, refresh)}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    COMMANDS[sys.argv[1]]()
