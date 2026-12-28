"""Measure the response to a broken threshold reference in a known good project."""

import argparse
import gzip
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
from unittest.mock import patch
import zipfile

from . import collect, portable, worker, workloads

MODULE = "evaluation.matched.changes.feedback"
HERE = Path(__file__).resolve().parent
MARK = "missingrate"


def pack(path):
    """Include this independent probe with the native builds runner."""
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "builds.zip"
        portable.pack(source)
        with zipfile.ZipFile(source) as base, zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:
            for file in base.namelist():
                if file != "manifest.json":
                    z.writestr(file, base.read(file))
            for file in ("adapters.py", "feedback.py"):
                z.write(HERE / file, "evaluation/matched/changes/" + file)
            manifest = {f: workloads.sha(z.read(f)) for f in z.namelist()}
            z.writestr("manifest.json", json.dumps(manifest, sort_keys=True))


def change(name, files):
    """Replace the first threshold in the invoice comparison, keeping line numbers."""
    field = "c113" if name == "F*" else "113"
    path, = [p for p, text in files.items() if field in text and not p.endswith(".lock")]
    text = files[path]
    if MARK in text:
        raise ValueError("identifier already defined")
    offset = text.index("if vn <= c113") + len("if vn <= ") if name == "F*" else text.index(field)
    end = re.match(field + r"(?:_i64|i64|_8|LL|L)?", text[offset:]).end() + offset
    prefix = "$" if name in ("PHP", "Perl", "Tcl", "Raptor") else ""
    edited = text[:offset] + prefix + MARK + text[end:]
    return {**files, path: edited}, dict(file=path, line=text.count("\n", 0, offset) + 1,
                                        digest=workloads.sha(edited.encode()))


def clues(message, edit):
    """Keep the exact match, excluding host paths, source excerpts and environment values."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", message.decode(errors="replace"))
    line, file = edit["line"], re.escape(Path(edit["file"]).name)
    location = re.search(rf'(?:{file}(?:[":(, ]+|", line | on line )|\bline[ :]+){line}\b', text, re.I)
    return dict(location=location.group() if location else "", identifier=MARK in text.lower(),
                bytes=len(message), message=workloads.sha(message))


class Rejection(Exception):
    pass


def observe(name, meter, seed, good):
    from .. import build, build_cost, toolchains
    from . import adapters
    files = adapters.prepare(name)
    if {k: workloads.sha(v.encode()) for k, v in files.items()} != good["sources"]:
        raise ValueError(name + " has different source")
    broken, edit = change(name, files)
    timed = build_cost.timed
    steps, messages = [], []

    def capture(clock, args, **opts):
        opts.update(check=False, capture_output=True)
        proc, measurement = timed(clock, args, **opts)
        steps.append(dict(**measurement, exit=proc.returncode))
        messages.append(proc.stderr)
        if proc.returncode:
            messages.append(proc.stdout)
            raise Rejection
        return proc, measurement

    with tempfile.TemporaryDirectory() as tmp, patch.object(toolchains, "files", return_value=broken), \
            patch.object(build, "files", return_value=broken), patch.object(build_cost, "timed", capture):
        try:
            folder, _, cmd, _ = worker.build(Path(tmp), name, broken, meter)
            if not good["steps"]:
                inputs, _ = workloads.fixture(seed, "invoice", good["threshold"])
                argv, opts = toolchains.channel(name, inputs)
                capture(meter, [*cmd, *argv], cwd=folder, timeout=60, **opts)
        except Rejection:
            pass
    if not steps:
        raise ValueError("no command observed")
    return dict(edit=edit, steps=steps, **clues(b"\n".join(messages), edit))


def identity(data):
    return dict(archive=workloads.sha(data), scripts={file: workloads.sha((HERE / file).read_bytes())
                                                      for file in ("feedback.py", "adapters.py")})


def measure(source, target, names):
    from . import adapters
    worker.configure(113)
    from .. import run
    from ..development.collect import machine, METER
    os.environ.update(run.ENV)
    raw = source.read_bytes()
    trial = json.loads(gzip.decompress(raw))
    seed = trial.get("protocol", trial)["seed"]
    rows = trial["rows"]
    todo = names or list(rows)
    protocol = identity(raw)
    cache = target.parent / "feedback"
    cache.mkdir(exist_ok=True)
    records = {}
    with tempfile.TemporaryDirectory() as tmp:
        meter = Path(tmp) / "meter"
        subprocess.run(["cc", "-O2", METER, "-o", meter], check=True)
        for name in random.Random(seed).sample(todo, len(todo)):
            saved = cache / (run.LANGS[name] + ".json")
            item = json.loads(saved.read_text()) if saved.is_file() else {}
            if item.get("protocol") != protocol:
                print(collect.utc(), "probe", name, flush=True)
                result = observe(name, meter, seed, rows[name]["lanes"][0])
                item = dict(protocol=protocol, name=name, machine=machine(), result=result, finished=collect.utc())
                temp = saved.with_suffix(".part")
                temp.write_text(json.dumps(item))
                temp.replace(saved)
            if item.pop("name") != name or item.pop("protocol") != protocol:
                raise ValueError("probe mismatch")
            records[name] = item
    if not names:
        payload = json.dumps(dict(protocol=protocol, rows=records), sort_keys=True).encode()
        target.write_bytes(gzip.compress(payload, mtime=0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    if args.native:
        return measure(args.source, args.output, args.names)
    from .. import upstream
    target = args.output.resolve()
    source = args.source.resolve(strict=True)
    box = upstream.sandbox(target.parent, offline=True, scratch=True)
    command = [sys.executable, "-Bu", "-m", MODULE, source, target, *args.names, "--native"]
    subprocess.run([*box, "--ro-bind", source, source, "--setenv", "PYTHONPATH", ".",
                    "--chdir", upstream.REPO, *command], check=True)


if __name__ == "__main__":
    main()
