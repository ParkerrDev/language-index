"""Find newer releases of every measured language, and install and test the ones with a recipe.

python3 -m evaluation.matched.upstream                 list what is newer, changing nothing
python3 -m evaluation.matched.upstream install [NAME]  install, repin and test the newer ones

upstream.json holds one rule per entry. "tag" is a pattern for release tags whose group is the
version. Without a tag newer than the pin, an entry pinned past its newest tag follows the
default branch, and no entry ever moves to something older. "asset" installs a release file after
checking the digest from GitHub or the publisher’s SHA256 file. "build" and "take" compile a clone. "how" names the
steps that still need a person, and "hold" lists releases that failed, with the reason.

Downloaded build scripts and compilers run in a sandbox that cannot read the home folder.
A version that cannot pass every answer is put back as it was and reported.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import cache
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

from . import fire, functional_build, koru, omega, ports

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
RULES = json.loads((HERE / "upstream.json").read_text())
HOME = Path.home()
JOBS = 8


def numbers(text):
    """The numbers of a version in order. A letter right after the last one, as in 2026-12a, counts too."""
    letter = re.search(r"\d([a-z])$", text)
    return tuple(int(n) for n in re.findall(r"\d+", text)) + ((ord(letter[1]),) if letter else ())


@cache
def token():
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    if not shutil.which("gh"):
        return ""
    return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()


def fetch(url, accept=None):
    head = {"User-Agent": "language-index"}
    if accept:
        head["Accept"] = accept
    if url.startswith("https://api.github.com/") and token():
        head["Authorization"] = "Bearer " + token()
    with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=60) as reply:
        return reply.read()


def remote(url):
    """The default branch head and every tag of a repository, with annotated tags resolved."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    text = subprocess.run(["git", "ls-remote", url, "HEAD", "refs/tags/*"], env=env,
                          capture_output=True, text=True, timeout=120, check=True).stdout
    head, tags = None, {}
    for line in text.splitlines():
        rev, ref = line.split("\t")
        if ref == "HEAD":
            head = rev
        elif ref.endswith("^{}") or ref.removeprefix("refs/tags/") not in tags:
            tags[ref.removeprefix("refs/tags/").removesuffix("^{}")] = rev
    return head, tags


def release(repo, tag):
    try:
        return json.loads(fetch(f"https://api.github.com/repos/{repo}/releases/tags/{tag}"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


@cache
def measured():
    """Version strings of the newest published edition."""
    found = [p for folder in ("docs/matched-runs", "data/runs") for p in (REPO / folder).glob("*.json.gz")]
    data = json.loads(gzip.decompress(max(found, key=lambda p: p.name).read_bytes()))
    return {name: info["version"] for name, info in data["entries"].items()}


# Entries with their own build module, and the commit each is pinned to.
NATIVE = {
    "Omega": (omega, omega.SHORT_COMMIT),
    "Alien": (functional_build, functional_build.ALIEN),
    "Gig": (functional_build, functional_build.GIG),
    "Koru": (koru, koru.COMMIT),
    "Fire": (fire, None),  # Fire is pinned by version and by the digests of its kit.
}
# The only variables a sandboxed build sees besides its own folders.
PASSED = """PATH LANG AGENT_TOOLS ALIEN_ROOT CRYSTAL_PATH CRYSTAL_WORKERS FIRE_ROOT GIG_ROOT KORU_ROOT KORU_ZIG
MATCHED_DOTNET_SDK OCAMLLIB OMEGA_ROOT SBCL_HOME SCALA_LIB TIKTOKEN_CACHE_DIR""".split()


def pinned(name):
    """The version label an entry was last measured with, and the commit it is pinned to."""
    if name in ports.CATALOGUE:
        module = ports.CATALOGUE[name]
        return module.VERSION, module.REVISION
    if name in NATIVE:
        commit = NATIVE[name][1]
        return (commit[:9], commit) if commit else (NATIVE[name][0].VERSION, None)
    return measured()[name], None


def address(name, rule):
    if "git" in rule:
        return rule["git"]
    repo = rule.get("repo")
    if not repo:
        repo = re.match(r"https://github\.com/([^/]+/[^/]+)", ports.CATALOGUE[name].SOURCE)[1]
    return f"https://github.com/{repo}.git"


def asset(name, rule, version, tag):
    """The release file of one version, or None while the tag has no published build."""
    if "sidecar" in rule:
        filename = rule["asset"].format(v=version, tag=tag)
        url = rule["sidecar"].format(v=version, tag=tag) + "/" + filename
        try:
            checksum = fetch(url + ".sha256").decode().split()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise
        if not checksum or not re.fullmatch("[a-f0-9]{64}", checksum[0]):
            raise ValueError(f"invalid SHA256 for {filename}")
        return {"name": filename, "browser_download_url": url, "digest": "sha256:" + checksum[0]}
    repo, at = address(name, rule).split("github.com/")[1].removesuffix(".git"), tag
    if "from" in rule:
        repo, at = rule["from"][0], rule["from"][1].format(v=version)
    found = release(repo, at)
    wanted = rule["asset"].format(v=version, tag=tag)
    return next((a for a in (found or {}).get("assets", []) if a["name"] == wanted), None)


def arch(package):
    data = json.loads(fetch(f"https://archlinux.org/packages/search/json/?name={package}"))
    version = next(r["pkgver"] for r in data["results"] if r["repo"] in ("core", "extra"))
    sdk = re.fullmatch(r"(\d+\.\d+)\.\d+\.sdk(\d+)", version)
    return f"{sdk[1]}.{sdk[2]}" if sdk else version


def look(name):
    """One entry's state: dict(state=current|update|waiting|fixed, old, new, rev, tag, why)."""
    rule = RULES[name]
    old, rev = pinned(name)
    out = dict(name=name, state="current", old=old, new=old, rev=rev, tag=None, why="")
    if "fixed" in rule:
        return {**out, "state": "fixed", "why": rule["fixed"]}
    if "arch" in rule:
        new = arch(rule["arch"])
        have = numbers(re.search(r"\d+(?:\.\d+)+", old)[0])
        size = min(3, len(have))
        return {**out, "state": "update", "new": new} if numbers(new)[:size] > have[:size] else out
    if "url" in rule:
        # MoonBit has no tags: its download page names the build behind each "latest" archive.
        builds = {i["name"]: re.match(r"v?(\S+) \((\S*) ?[\d-]+\)", i["version"]) for i in json.loads(fetch(rule["url"]))["items"][:2]}
        new = f"moonc {builds['moonc'][1]}, moon {builds['moon'][1]}"
        return {**out, "state": "update", "new": new, "rev": f"moonc v{builds['moonc'][1]}, moon {builds['moon'][2]}"} if new != old else out
    head, tags = remote(address(name, rule))
    pattern = re.compile(rule["tag"]) if "tag" in rule else None
    versions = {}
    for tag, at in tags.items():
        match = pattern and pattern.fullmatch(tag)
        if match:
            versions[re.sub("[-_]", ".", match[1]) if "asset" not in rule else match[1]] = (tag, at)
    if name in NATIVE:
        old = next((v for v, (_, at) in versions.items() if at == rev), old)
        out.update(old=old, new=old)
    have = numbers(re.search(r"\d+(?:[.-]\d+)*(?:[a-z]$)?", old)[0]) if versions and not (rev or "").startswith(old) else ()
    for version in sorted(versions, key=numbers, reverse=True):
        tag, at = versions[version]
        if numbers(version)[:max(len(have), 3)] <= have:
            break
        if version in rule.get("hold", {}):
            out["why"] = f"{version} is held back: {rule['hold'][version]}"
            continue
        if not have and not follows(address(name, rule), rev, at):
            break
        if "asset" in rule and not asset(name, rule, version, tag):
            out.update(state="waiting", why=f"{version} is tagged, but has no published build yet")
            continue
        return {**out, "state": "update", "new": version, "rev": at, "tag": tag}
    if rev is None or rev in tags.values() or head == rev or "asset" in rule:
        tag = next((v[0] for v in versions.values() if v[1] == rev), None)
        return out if installed(name) else {**out, "state": "update", "tag": tag}
    return {**out, "state": "update", "new": renamed(old, rev, head), "rev": head}


def folder(name):
    return Path(os.environ["AGENT_TOOLS"]).resolve(strict=True) / (name if name in NATIVE else ports.CATALOGUE[name].NAME)


def installed(name):
    """False only when this machine keeps the compilers and the entry's folder is missing."""
    managed = name in NATIVE or name in ports.CATALOGUE
    return not managed or "AGENT_TOOLS" not in os.environ or folder(name).exists()


def follows(url, old, new):
    """Whether commit new contains commit old."""
    repo = url.split("github.com/")[1].removesuffix(".git")
    return json.loads(fetch(f"https://api.github.com/repos/{repo}/compare/{old}...{new}?per_page=1"))["behind_by"] == 0


def renamed(version, old, new):
    """The version label with the commit it names replaced, keeping its length."""
    for size in range(40, 6, -1):
        if old[:size] in version:
            return version.replace(old[:size], new[:size])
    return version


def survey(names=None):
    def safe(name):
        for delay in (0, 2, 8):
            time.sleep(delay)
            try:
                return look(name)
            except Exception as error:
                if delay < 8 and isinstance(error, (OSError, subprocess.SubprocessError)):
                    continue
                return dict(name=name, state="error", old="", new="", rev=None, tag=None, why=f"{type(error).__name__}: {error}")

    with ThreadPoolExecutor(12) as pool:
        return list(pool.map(safe, names or RULES))


# Installing ----------------------------------------------------------------


def layered(path, target):
    """Mount path at target with a writable layer on top that disappears with the sandbox."""
    return ["--overlay-src", path, "--tmp-overlay", target] if path.is_dir() else []


def go_module_cache():
    """Find the local module cache before the sandbox replaces HOME and GOPATH."""
    if shutil.which("go"):
        env = {**os.environ, "GOTOOLCHAIN": "local", "GOPROXY": "off"}
        command = subprocess.run(["go", "env", "GOMODCACHE"], capture_output=True, text=True, env=env)
        value = Path(command.stdout.strip())
        if command.returncode == 0 and value.is_absolute() and (value / "cache/download").is_dir():
            return value
    return HOME / "go/pkg/mod"


def sandbox(work, writable=(), offline=False, scratch=False):
    """bwrap arguments: the system and toolchains read-only and no home folder.

    Installing needs the network, builds and timing run offline with the host's devices. Timing
    also sees the host's processes, because the collector records what else is running. With
    scratch, compilers may write to their own folders and package caches. Nothing they write
    stays, and build servers they leave behind end with the sandbox."""
    args = ["bwrap", "--ro-bind", "/", "/", "--tmpfs", "/tmp", "--tmpfs", "/run", "--tmpfs", HOME,
            "--unshare-user", "--unshare-ipc", "--die-with-parent", "--new-session", "--clearenv"]
    args += ["--dev-bind", "/dev", "/dev", "--unshare-net"] if offline else ["--dev", "/dev"]
    if scratch or not offline:
        args += ["--unshare-pid", "--proc", "/proc"]
    if Path("/run/systemd/resolve").exists():
        args += ["--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve"]
    shown = [HOME / ".rustup", HOME / ".cargo/bin", HOME / ".cargo/registry", HOME / ".local/share/mise", HOME / ".local/share/uv/python",
             REPO, *HOME.glob(".cache/metal-*"), HOME / ".cache/ms-playwright"]
    shown += [Path(p) for p in os.environ.get("SANDBOX_SHOW", "").split(":") if p]
    for path in shown:
        args += ["--ro-bind-try", path, path]
    for path in (work, *writable):
        args += ["--bind", path, path]
    env = dict(HOME=work / "home", CARGO_HOME=work / "home/cargo", GOPATH=work / "home/go", XDG_CACHE_HOME=work / "home/cache",
               RUSTUP_HOME=HOME / ".rustup", JOBS=JOBS)
    env.update({key: os.environ[key] for key in PASSED + os.environ.get("SANDBOX_ENV", "").split() if key in os.environ})
    (work / "home").mkdir(exist_ok=True)
    if scratch:
        tools = Path(os.environ["AGENT_TOOLS"]).resolve(strict=True)
        args += layered(tools, tools)
        args += layered(HOME / ".cargo/registry", work / "home/cargo/registry")
        args += layered(HOME / ".nuget/packages", work / "home/.nuget/packages")
        args += layered(go_module_cache(), work / "home/go/pkg/mod")
    for key, value in env.items():
        args += ["--setenv", key, value]
    return [str(a) for a in args]


def run(args, log, cwd, timeout=5400):
    with log.open("ab") as out:
        done = subprocess.run([str(a) for a in args], cwd=cwd, stdout=out, stderr=out, stdin=subprocess.DEVNULL, timeout=timeout)
    if done.returncode:
        tail = log.read_text(errors="replace").strip().splitlines()[-1:]
        raise RuntimeError(f"exit {done.returncode}: {' '.join(tail)[:200]} (log {log})")


def unpack(file, folder):
    if zipfile.is_zipfile(file):
        with zipfile.ZipFile(file) as archive:
            for info in archive.infolist():
                path = Path(archive.extract(info, folder))
                if path.is_file() and info.external_attr >> 16:
                    path.chmod(info.external_attr >> 16 & 0o755)
        return True
    if tarfile.is_tarfile(file):
        with tarfile.open(file) as archive:
            archive.extractall(folder, filter="data")
        return True
    return False


def place(folder, stage, tool):
    """Move an unpacked release into stage so that the tool lands at its pinned path."""
    parts = Path(tool).parts
    for skip in range(len(parts)):
        tail = Path(*parts[skip:])
        hits = [p for p in folder.rglob(parts[-1]) if p.is_file() and p.parts[-len(tail.parts):] == tail.parts]
        if hits:
            hit = min(hits, key=lambda p: len(p.parts))
            root = hit.parents[len(tail.parts) - 1]
            target = stage.joinpath(*parts[:skip])
            target.mkdir(parents=True, exist_ok=True)
            for item in root.iterdir():
                shutil.move(item, target / item.name)
            return
    raise RuntimeError(f"the release has no {parts[-1]}")


def obtain(found, rule, work, stage, tool, log):
    name = found["name"]
    if "asset" in rule:
        item = asset(name, rule, found["new"], found["tag"])
        raw = fetch(item["browser_download_url"])
        if not item.get("digest"):
            raise RuntimeError("the release records no digest")
        if "sha256:" + sha256(raw).hexdigest() != item["digest"]:
            raise RuntimeError("the download does not match its digest")
        file = work / item["name"]
        file.write_bytes(raw)
        (work / "unpacked").mkdir()
        if unpack(file, work / "unpacked"):
            place(work / "unpacked", stage, tool)
        else:
            (stage / tool).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(file, stage / tool)
            (stage / tool).chmod(0o755)
        return
    if "archives" in rule:
        for number, (url, target) in enumerate(rule["archives"].items()):
            file = work / f"archive{number}"
            file.write_bytes(fetch(url))
            if not number:
                found["rev"] += ", archive sha256 " + sha256(file.read_bytes()).hexdigest()
            (stage / target).mkdir(parents=True, exist_ok=True)
            unpack(file, stage / target)
        for command in rule["build"]:
            run([*sandbox(work), "--setenv", "STAGE", stage, "--chdir", stage, "sh", "-ec", command], log, stage)
        return
    if not rule["build"]:
        repo = address(name, rule).split("github.com/")[1].removesuffix(".git")
        for source, target in rule["take"].items():
            (stage / target).parent.mkdir(parents=True, exist_ok=True)
            (stage / target).write_bytes(fetch(f"https://raw.githubusercontent.com/{repo}/{found['rev']}/{source}"))
            (stage / target).chmod(0o755)
        return
    clone = work / "clone"
    clone.mkdir()
    part = ["--filter=blob:none"] if "sparse" in rule else []
    steps = [["init", "-q"], ["remote", "add", "origin", address(name, rule)]]
    steps += [["sparse-checkout", "set", *rule["sparse"]]] if part else []
    steps += [["fetch", "-q", "--depth", "1", *part, "origin", found["rev"]], ["checkout", "-q", "FETCH_HEAD"]]
    for args in steps:
        run(["git", *args], log, clone)
    box = sandbox(work, [stage])
    path = os.environ["PATH"]
    if (stage / "lean").is_dir():
        path = f"{next((stage / 'lean').glob('*/bin'))}:{path}"
    for command in rule["build"]:
        run([*box, "--setenv", "STAGE", stage, "--setenv", "PATH", path, "--chdir", clone, "sh", "-ec", command], log, clone)
    for source, target in rule.get("take", {}).items():
        (stage / target).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["cp", "-a", "--reflink=auto", f"{clone}/{source}", f"{stage}/{target}"], check=True)


def repin(path, module, changes):
    """Replace each pin where it is assigned, or its quoted value where one line assigns several."""
    text = path.read_text()
    for key, value in changes.items():
        line = re.compile(rf'^({key} = )"[^"\n]*"', re.M)
        found = line if line.search(text) else re.compile(f'()"{re.escape(getattr(module, key))}"')
        text, count = found.subn(lambda m: f'{m[1]}"{value}"', text)
        if count != 1:
            raise RuntimeError(f"{path.name} has {count} places for {key}")
    path.write_text(text)


def pins(found, module, stage, tool):
    changes = dict(VERSION=found["new"], REVISION=found["rev"], DIGEST=sha256((stage / tool).read_bytes()).hexdigest())
    source = module.SOURCE.replace(module.REVISION, found["rev"]).replace(module.VERSION, found["new"])
    return changes | {k: v for k, v, old in (("TOOL", tool, module.TOOL), ("SOURCE", source, module.SOURCE)) if v != old}


def native_pins(found, stage):
    def digest(path):
        return sha256((stage / path).read_bytes()).hexdigest()

    def printed(text, pattern):
        return re.search(pattern, text)[1]

    name, rev, new = found["name"], found["rev"], found["new"]
    if name == "Fire":
        return dict(VERSION=new, COMPILER=digest(".fire-build/firec"), LINKER=digest("bootstrap/link.sh"))
    if name == "Omega":
        release = {"SHORT_RELEASE": new} if found["tag"] else {}
        return dict(SHORT_VERSION=rev[:9], SHORT_COMMIT=rev, SHORT_COMPILER=digest("omc"), **release)
    if name == "Alien":
        return dict(ALIEN=rev, STAGE0=digest("tools/bootstrap/stage0_vm.c"), COMPILER=digest("build/xa_compiler_all.aln"))
    if name == "Gig":
        return dict(GIG=rev, GIG_VERSION=printed((stage / "build.zig.zon").read_text(), r'\.version = "([^"]+)"'))
    return dict(COMMIT=rev, VERSION=printed((stage / "src/main.zig").read_text(), r'(?m)^const version = "([^"]+)"'))


def install(found):
    """Install, repin and test one entry. Returns None, or the reason it stayed as it was."""
    name, rule = found["name"], RULES[found["name"]]
    if "how" in rule or not ("asset" in rule or "build" in rule):
        return "needs a person: " + rule.get("how", "see upstream.json")
    module = NATIVE[name][0] if name in NATIVE else ports.CATALOGUE[name]
    file = Path(module.__file__)
    before = file.read_text()
    home = folder(name)
    root = home.parent
    old, log = root / f"{home.name}.old", root / f"{home.name}.log"
    log.unlink(missing_ok=True)
    if old.exists():
        shutil.rmtree(old)
    work = Path(tempfile.mkdtemp(prefix="new-", dir=root.parent))
    moved = False
    try:
        stage = work / "stage"
        stage.mkdir()
        for item in rule.get("carry", []):
            subprocess.run(["cp", "-a", "--reflink=auto", home / item, stage / item], check=True)
        tool = ".fire-build/firec" if name == "Fire" else None if name in NATIVE else module.TOOL.replace(module.VERSION, found["new"])
        obtain(found, rule, work, stage, tool, log)
        changes = native_pins(found, stage) if name in NATIVE else pins(found, module, stage, tool)
        if home.exists():
            home.rename(old)
        stage.rename(home)
        moved = True
        repin(file, module, changes)
        test(name, root, work, log)
        return None
    except Exception as error:
        file.write_text(before)
        if moved:
            shutil.rmtree(home)
            if old.exists():
                old.rename(home)
        return f"{type(error).__name__}: {error}"
    finally:
        shutil.rmtree(work, ignore_errors=True)


class WrongAnswer(RuntimeError):
    pass


def test(name, root, work, log):
    """Build the port and check all 18,580 answers, inside the sandbox and without the clone."""
    shutil.rmtree(work / "clone", ignore_errors=True)
    build = root.parent / "build"
    build.mkdir(exist_ok=True)
    if name in NATIVE:
        command = ["-m", "evaluation.matched.upstream", "verify", name]
    else:
        command = ["-m", "evaluation.matched.catalogue.check", ports.CATALOGUE[name].__name__.rsplit(".", 1)[1], "--extra"]
    failed = None
    try:
        run([*sandbox(work, [build, folder(name)]), "--chdir", REPO, sys.executable, "-B", *command], log, REPO)
    except RuntimeError as error:
        failed = error
    lines = log.read_text(errors="replace").splitlines()
    result = next((l for l in reversed(lines) if "answers checked" in l), "")
    if failed and result:
        failures = [line for line in lines if line.startswith("FAIL q")]
        # The checker also rejects stderr, timeouts and launch failures. These can
        # be host setup problems and must not blacklist a release as incorrect.
        if not failures or any(not re.match(r"FAIL q\d+ \S+ rc=0 line=\d+ ", line) for line in failures):
            raise RuntimeError(f"launch check failed, see {log}") from failed
        wrong = sorted({line.split()[2] for line in failures})
        raise WrongAnswer(f"wrong answers in {len(wrong)} programs: {', '.join(wrong[:6])}")
    if failed:
        raise failed
    if not result.startswith("0 failing launches, 18580 answers checked"):
        raise RuntimeError("the answer check did not finish")


def verify(name):
    """The catalogue's answer check for an entry with its own build module."""
    from . import toolchains
    from .catalogue import check
    from .run import EDITION, ENV

    os.environ.update(ENV)
    bad = total = 0
    with tempfile.TemporaryDirectory() as folder:
        info, command = toolchains.build(Path(folder), name, EDITION)
        print(info["version"], flush=True)
        env = dict(os.environ)
        for inputs, _, problem in check.results(command, env, Path(folder) / toolchains.LANGS[name], True):
            total += len(inputs)
            bad += problem is not None
            if problem:
                print(problem, flush=True)
    print(f"{bad} failing launches, {total} answers checked")
    return int(bad > 0)


def update(row):
    """Install the newest version that passes. A tagged one that fails is held back with its reason."""
    while True:
        problem = install(row)
        done = {**row, "state": "held", "why": problem} if problem else {**row, "state": "installed", "why": ""}
        print(f"{row['name']}: " + (f"kept {row['old']}, not {row['new']}: {problem}" if problem else f"now {row['new']}"), flush=True)
        if not problem or not problem.startswith("WrongAnswer") or not row["tag"]:
            return done
        RULES[row["name"]].setdefault("hold", {})[row["new"]] = problem.split(": ", 1)[1]
        store()
        row = look(row["name"])
        if row["state"] != "update":
            return done


def store():
    """Write the rules back, one entry per line, and only add what this process learned."""
    path = HERE / "upstream.json"
    rules = json.loads(path.read_text())
    for name, rule in RULES.items():
        if rule.get("hold"):
            rules[name].setdefault("hold", {}).update(rule["hold"])
    lines = [f" {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in rules.items()]
    path.write_text("{\n" + ",\n".join(lines) + "\n}\n")


def show(rows):
    for state, title in (("update", "Newer"), ("waiting", "Waiting"), ("fixed", "Fixed"), ("error", "Could not check")):
        picked = [r for r in rows if r["state"] == state]
        if picked:
            print(title)
        for row in picked:
            rule = RULES[row["name"]]
            auto = "asset" in rule or "build" in rule
            note = row["why"] or ("" if auto and "how" not in rule else rule.get("how", "installed by the system or by hand"))
            change = f"{row['old']} -> {row['new']}" if state == "update" else row["old"]
            print(f"  {row['name']:<22} {change}" + (f"  ({note})" if note else ""))
    print(sum(r["state"] in ("current", "waiting", "fixed") for r in rows), "of", len(rows), "entries are at their newest usable version")


def main():
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("action", nargs="?", choices=("list", "install", "verify"), default="list")
    cli.add_argument("names", nargs="*")
    cli.add_argument("--json", type=Path, help="also write the result here")
    opt = cli.parse_args()
    unknown = set(opt.names) - set(RULES)
    if unknown:
        cli.error("unknown entries: " + ", ".join(sorted(unknown)))
    if opt.action == "verify":
        return max(verify(name) for name in opt.names)
    rows = survey(opt.names)
    show(rows)
    if opt.action == "install":
        rows = [update(row) if row["state"] == "update" else row for row in rows]
    if opt.json:
        opt.json.write_text(json.dumps(rows, indent=1) + "\n")
    return int(any(r["state"] == "error" for r in rows))


if __name__ == "__main__":
    sys.exit(main())
