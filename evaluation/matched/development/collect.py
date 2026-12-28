"""Run one native device in disposable directories. Nothing is uploaded."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

from ..build_cost import timed
from . import fixtures, ports
from .ports import digest

ROUNDS = 3
REPLAYS = 5
DEFECTS = ("typo", "arity", "unused", "discard", "bounds")
SMOKE = b"a" + bytes(range(256)) * 4 + bytes(range(255, -1, -1))
METER = ports.REPO / "evaluation/observe/meter.c"


def protocol():
    """Bind each device's measurements to the runner it actually used."""
    files = [METER, ports.HERE.parent / "build_cost.py",
             *(ports.HERE / file for file in ("collect.py", "fixtures.py", "ports.py"))]
    return {p.name: digest(p.read_bytes()) for p in files}


def utc():
    return datetime.now(timezone.utc).isoformat()


def machine():
    if sys.platform == "darwin":
        cpu = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        system = "macOS " + platform.mac_ver()[0]
    else:
        text = Path("/proc/cpuinfo").read_text()
        cpu = next((line.split(":")[-1].strip() for line in text.splitlines()
                    if line.startswith("model name")), platform.machine())
        system = "Linux " + platform.release()
    return dict(cpu=cpu, system=system, arch=platform.machine(), cores=os.cpu_count(),
                load=list(os.getloadavg()), python=platform.python_version())


def measure(meter, args, cwd, env, data=None):
    process, row = timed(meter, args, cwd=cwd, env=env, capture_output=True,
                         input=data if data is not None else b"", timeout=120)
    if sys.platform == "darwin":
        row["rss_kib"] = (row["rss_kib"] + 1023) // 1024
    return process, row


def require(process, wanted=None):
    if process.returncode or (wanted is not None and (process.stdout != wanted or process.stderr)):
        raise ValueError(f"{process.args[0]} exited {process.returncode}, "
                         f"stdout {process.stdout[:80]!r}, stderr {process.stderr[-600:]!r}")


class Project:
    def __init__(self, root, name, cross):
        self.folder = root / "src"
        self.folder.mkdir(parents=True)
        self.name = name
        self.cross = cross
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CARGO_NET_OFFLINE="true")
        if name == "Blood":
            self.env.update(HOME=str(root), XDG_CACHE_HOME=str(root / "cache"))
        if name == "Metal":
            self.env["PYTHONPATH"] = str(ports.REPO)
        self.build, self.run, self.version = ports.commands(name, cross)
        for path, source in ports.sources(name).items():
            (self.folder / path).write_text(source)
        self.main = self.folder / ("suite." + ports.EXT[name])
        self.source = self.main.read_text()
        if cross:
            shutil.copyfile(cross, self.folder / "suite")
            (self.folder / "suite").chmod(0o700)

    def artifact(self):
        path = self.folder / self.run[0] if self.build or self.cross else self.main
        return digest(path.read_bytes())

    def cycle(self, meter, weight):
        if weight != 3:
            self.main.write_text(ports.edit(self.source, weight))
        build = None
        if self.build:
            proc, build = measure(meter, self.build, self.folder, self.env)
            require(proc)
        proc, check = measure(meter, self.run, self.folder, self.env, SMOKE)
        require(proc, fixtures.answer(SMOKE, weight))
        return dict(build=build, check=check, output=digest(proc.stdout), weight=weight)

    def diagnostic(self, meter, defect):
        if defect == "bounds":
            bad, line = ports.bounds_probe(self.name, self.source)
        else:
            bad, line = ports.inject(self.name, self.source, defect)
        self.main.write_text(bad)
        proc, cost = measure(meter, self.build or self.run, self.folder, self.env,
                             b"e123" if defect == "bounds" else SMOKE)
        message = (proc.stderr + (proc.stdout if self.build else b"")).decode(errors="replace")
        # Only count a warning that identifies this edit. No credit for a banner or an unrelated warning.
        locate = re.search(rf"{re.escape(self.main.name)}(?:[\":(, ]+|\", line ){line}\b", message)
        if self.name == "Metal":
            locate = locate or re.search(rf"\bline[ :]+{line}\b", message)
        error = proc.returncode != 0
        return dict(rejected=error, located=bool(locate), stage="build" if self.build else "run",
                    diagnostic_bytes=len(message.encode()), cost=cost)


def controls(project):
    def launch(data):
        return subprocess.run(project.run, cwd=project.folder, env=project.env, input=data,
                              timeout=20, capture_output=True)

    for data in fixtures.CHECKS:
        require(launch(data), fixtures.answer(data))
    rejected = []
    for data in fixtures.REJECT:
        p = launch(data)
        rejected.append(p.returncode == 1 and not p.stdout)
    return rejected


def trials(project, meter, corpus, seed):
    rows = {k: [] for k in corpus}
    for turn in range(REPLAYS + 1):
        for key in random.Random(seed + turn).sample(list(corpus), len(corpus)):
            data, want = corpus[key]
            proc, cost = measure(meter, project.run, project.folder, project.env, data)
            require(proc, want)
            if turn:
                rows[key].append(dict(**cost, output=digest(proc.stdout)))
    return rows


def iteration(base, name, meter, i):
    projects = [Project(base / lane, name, None) for lane in ("first", "second")]
    clean = [p.cycle(meter, 3) for p in projects]
    artifacts = [p.artifact() for p in projects]
    single = projects[0].cycle(meter, 5 + 6 * i)
    # Restore both worktrees to the same starting revision before simultaneous edits.
    projects[0].main.write_text(projects[0].source)
    projects[0].cycle(meter, 3)
    with ThreadPoolExecutor(2) as pool:
        start = time.monotonic_ns()
        jobs = [pool.submit(p.cycle, meter, 7 + 6 * i + 2 * j) for j, p in enumerate(projects)]
        pair = [job.result() for job in jobs]
        elapsed = time.monotonic_ns() - start
    return dict(clean=clean, artifacts=artifacts, edit=single, pair=pair, pair_ns=elapsed)


def observe(root, name, meter, corpus, seed, cross):
    project = Project(root / "control", name, cross)
    if project.version:
        info = subprocess.run(project.version, capture_output=True, timeout=20, env=project.env)
        require(info)
        version = (info.stdout or info.stderr).decode().splitlines()[0]
    else:
        version = "sha256:" + digest((cross or (ports.REPO / "metal-cross")).read_bytes())
    project.cycle(meter, 3)
    rejections = controls(project)
    rows = trials(project, meter, corpus, seed)
    builds, diagnostics = [], {}
    if not cross:
        for i in range(ROUNDS):
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                builds.append(iteration(Path(tmp), name, meter, i))
        for defect in DEFECTS:
            diagnostics[defect] = project.diagnostic(meter, defect)
    return dict(version=version, sources=ports.identity(name), cross=bool(cross),
                rejected=rejections, runs=rows, rounds=builds, diagnostics=diagnostics)


def collect(names, seed, cross=None, *, strict=False):
    corpus = {k: (b, fixtures.answer(b)) for k, b in fixtures.inputs(seed)}
    result = dict(protocol=1, scripts=protocol(), seed=seed, started=utc(), machine=machine(), entries={},
                  inputs={k: digest(v[0]) for k, v in corpus.items()})
    with tempfile.TemporaryDirectory() as temp:
        meter = Path(temp) / "meter"
        subprocess.run(["cc", "-O2", METER, "-o", meter], check=True)
        for name in random.Random(seed).sample(names, len(names)):
            with tempfile.TemporaryDirectory(dir=temp) as base:
                try:
                    entry = observe(Path(base), name, meter, corpus, seed, cross if name == "Metal" else None)
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                    if strict:
                        raise
                    print(f"{name}: {exc}", file=sys.stderr, flush=True)
                    entry = {"missing": "toolchain unavailable" if isinstance(exc, FileNotFoundError) else "check failed"}
                result["entries"][name] = entry
    return dict(**result, finished=utc(), end_load=list(os.getloadavg()))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--seed", type=int, required=True)
    cli.add_argument("--cross-metal", type=Path)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--strict", action="store_true")
    cli.add_argument("names", nargs="*")
    args = cli.parse_args()
    raw = json.dumps(collect(args.names or list(ports.EXT), args.seed, args.cross_metal, strict=args.strict))
    if args.output:
        args.output.write_text(raw + "\n")
    else:
        print(raw)


if __name__ == "__main__":
    main()
