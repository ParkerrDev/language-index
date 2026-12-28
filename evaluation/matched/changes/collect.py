"""Build the three revisions offline and retain every reading for replay."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import json
import multiprocessing
from pathlib import Path
import random
import subprocess
import sys
import tempfile

from . import worker, workloads

HERE = Path(__file__).resolve().parent
MODULE = "evaluation.matched.changes.collect"


def identity(trial, seed):
    from .. import run
    from ..development.collect import METER
    paths = [HERE / f for f in ("worker.py", "workloads.py", "collect.py")] + [METER]
    return dict(edition=run.EDITION, archive=workloads.sha(trial), seed=seed,
                scripts={p.name: workloads.sha(p.read_bytes()) for p in paths})


def utc():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def workers(seed, meter):
    ctx = multiprocessing.get_context("spawn")
    pair = ctx.Barrier(2)
    children, pipes = [], []
    try:
        for lane in range(3):
            parent, child = ctx.Pipe()
            job = ctx.Process(target=worker.work, args=(child, meter, seed, lane, pair if lane else None))
            job.start()
            children.append(job)
            pipes.append(parent)
            child.close()
        yield pair, pipes
    finally:
        for pipe in pipes:
            try:
                pipe.send(None)
            except (OSError, EOFError):
                pass
            pipe.close()
        for job in children:
            job.join(5)
            if job.is_alive():
                job.kill()
                job.join()


def measure(name, pair, pipes):
    start = utc()
    pipes[0].send(name)
    base = pipes[0].recv()
    if isinstance(base, str):
        raise RuntimeError(base)
    pair.reset()
    for pipe in pipes[1:]:
        pipe.send(name)
    rows = [p.recv() for p in pipes[1:]]
    errors = [r for r in rows if isinstance(r, str)]
    if errors:
        raise RuntimeError("\n".join(errors))
    return dict(started=start, finished=utc(), lanes=[base, *rows])


def inside(root, trial, seed, names):
    from .. import run
    from ..development.collect import machine, METER
    manifest = identity(trial.read_bytes(), seed)
    files = root / "results"
    files.mkdir(exist_ok=True)
    todo = names or list(run.LANGS)
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        meter = Path(tmp) / "meter"
        subprocess.run(["cc", "-O2", METER, "-o", meter], check=True)
        with workers(seed, meter) as (pair, pipes):
            for name in random.Random(seed).sample(todo, len(todo)):
                target = files / (run.LANGS[name] + ".json")
                if target.exists() and json.loads(target.read_text())["protocol"] == manifest:
                    continue
                print(utc(), "start", name, flush=True)
                try:
                    result = measure(name, pair, pipes)
                    item = dict(protocol=manifest, name=name, machine=machine(), **result)
                    temp = target.with_suffix(".part")
                    temp.write_text(json.dumps(item))
                    temp.replace(target)
                    print(utc(), "checked", name, flush=True)
                except RuntimeError as exc:
                    print("failed", name, exc, flush=True)
                    failures.append(name)
    if failures:
        raise SystemExit(f"failed checks: {failures}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("seed", type=int)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--inside", action="store_true")
    args = parser.parse_args()
    if args.inside:
        return inside(args.work, args.trial, args.seed, args.names)
    from .. import upstream, run
    root = args.work.resolve()
    root.mkdir(parents=True, exist_ok=True)
    trial = args.trial.resolve(strict=True)
    box = upstream.sandbox(root, offline=True, scratch=True)
    command = [sys.executable, "-Bu", "-m", MODULE, root, trial, str(args.seed), *args.names, "--inside"]
    result = subprocess.run([*box, "--ro-bind", trial, trial, "--setenv", "PYTHONPATH", ".",
                    "--chdir", upstream.REPO, *command])
    if result.returncode:
        raise SystemExit(result.returncode)
    if args.names:
        return
    protocol = identity(trial.read_bytes(), args.seed)
    rows = {}
    for name, ext in run.LANGS.items():
        rec = json.loads((root / "results" / (ext + ".json")).read_text())
        if rec.pop("name") != name or rec.pop("protocol") != protocol:
            raise ValueError("mismatched observation for " + name)
        rows[name] = rec
    raw = json.dumps(dict(protocol=protocol, rows=rows), sort_keys=True).encode()
    (root / "changes.json.gz").write_bytes(gzip.compress(raw, mtime=0))


if __name__ == "__main__":
    main()
