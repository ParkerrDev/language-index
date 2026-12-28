"""Run the shared programs natively on a second machine with installed compilers."""

import argparse
import gzip
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile
import zipfile

from . import collect, worker, workloads

NATIVE = ("C", "C++", "Go", "Rust", "Swift", "Python", "JavaScript")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pack(path):
    paths = [ROOT / "evaluation" / p for p in (
        "observe/meter.c", "observe/__init__.py", "observe/report.py", "field/cases.py")]
    matched = HERE.parent
    paths += [matched / p for p in (
        "build.py", "build_cost.py", "cases.py", "emit.py", "programs.py", "toolchains.py",
        "ports.py", "drivers.py", "functional.py", "functional_build.py", "fire.py", "omega.py",
        "koru.py", "short.py", "run.py", "Cargo.lock.in", "Cargo.toml.in", "clippy.toml",
        "development/__init__.py", "development/collect.py", "development/fixtures.py",
        "development/ports.py", "changes/__init__.py", "changes/worker.py",
        "changes/collect.py", "changes/workloads.py", "changes/portable.py")]
    paths += list((matched / "catalogue").glob("*.py"))
    paths += list((ROOT / "evaluation/field/programs").glob("*/main.c"))
    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(paths):
            z.write(p, p.relative_to(ROOT))
        for package in ("evaluation", "evaluation/field", "evaluation/matched"):
            z.writestr(package + "/__init__.py", "")
        manifest = {f: workloads.sha(z.read(f)) for f in z.namelist()}
        z.writestr("manifest.json", json.dumps(manifest, sort_keys=True))


def cli_inputs(seed):
    from .. import cases, run
    for index, key in enumerate(cases.TASKS):
        pairs = cases.cases(key) * run.COPIES
        random.Random(f"portable/{key}/{seed}").shuffle(pairs)
        yield key, ([str(index), *(s for s, _ in pairs)], "".join(f"{n}\n" for _, n in pairs).encode())


def release(name, meter, seed):
    from .. import build_cost, toolchains
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        with build_cost.recording(meter) as steps:
            info, cmd = toolchains.build(root, name)
        runs = {}
        for key, fixture in cli_inputs(seed):
            def one():
                return worker.launch(name, root / toolchains.LANGS[name], meter, cmd, fixture)
            one()
            runs[key] = [one() for _ in range(workloads.REPEATS)]
    return dict(steps=steps, version=info["version"], sources=info["sources"], runs=runs)


def measure(seed, names):
    from .. import run
    from ..development.collect import METER, machine
    os.environ.update(run.ENV)
    result = dict(edition=run.EDITION, seed=seed, started=collect.utc(), machine=machine(),
                  runner=workloads.sha(Path(__file__).read_bytes()), rows={})
    with tempfile.TemporaryDirectory() as tmp:
        meter = Path(tmp) / "meter"
        subprocess.run(["cc", "-O2", METER, "-o", meter], check=True)
        with collect.workers(seed, meter) as (pair, pipes):
            for name in random.Random(seed).sample(names, len(names)):
                print("Measuring", name, flush=True)
                series = release(name, meter, seed)
                result["rows"][name] = dict(**collect.measure(name, pair, pipes), release=series)
    return dict(**result, finished=collect.utc())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--pack", action="store_true")
    parser.add_argument("names", nargs="*")
    args = parser.parse_args()
    if args.pack:
        return pack(args.output)
    if args.seed is None or "C" not in args.names or not set(args.names) <= set(NATIVE):
        parser.error("supply --seed and installed languages including C")
    result = measure(args.seed, args.names)
    with args.output.open("xb") as file:
        file.write(gzip.compress(json.dumps(result, sort_keys=True).encode(), mtime=0))


if __name__ == "__main__":
    main()
