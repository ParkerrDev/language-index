"""One source variant per fresh Python process, isolated from the historical suite."""

import ast
import os
from pathlib import Path
import subprocess
import tempfile
import time

from . import workloads as suite


def configure(threshold):
    from .. import cases, emit, programs
    # Set the worker's input before importing the backends and their cached emitters.
    selected = {f.__name__: title for f, title in suite.TASKS.items()}
    cases.TASKS = emit.TASKS = selected
    cases.NUMERIC = emit.NUMERIC = {"invoice"}
    # Only the first of the three fixed Rust dispatch groups contains arms.
    driver = emit.rust_driver

    def small_driver(kernels):
        text = driver(kernels)
        for group in (1, 2):
            signature = f"fn part{group}(k:usize,a:&str)"
            text = text.replace(signature, signature.replace(",a:", ",_a:"))
        return text

    emit.rust_driver = small_driver
    for f in suite.TASKS:
        setattr(programs, f.__name__, f)
    for statement in emit.body("invoice"):
        for node in ast.walk(statement):
            if isinstance(node, ast.Constant) and node.value == 113:
                node.value = threshold


def prepare(name):
    from .. import toolchains, ports
    if name == "Lumen":
        ports.CATALOGUE[name].GROUP = len(suite.NAMES)
    if name != "Kova":
        return toolchains.files(name)
    # The archived Kova formatter snapshot belongs to the other suite.
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "suite.kova"
        file.write_text(ports.generated(name))
        subprocess.run(["kova", "check", file.name], cwd=tmp, check=True, timeout=60, capture_output=True)
        return {file.name: file.read_text()}


def build(base, name, sources, meter):
    from .. import build_cost, toolchains
    from ..build import sha
    folder = base / toolchains.LANGS[name]
    with build_cost.recording(meter) as steps:
        if name == "Kova":
            folder.mkdir()
            (folder / "suite.kova").write_text(sources["suite.kova"])
            build_cost.invoke(toolchains.BUILD["kova"].split(), cwd=folder, check=True, timeout=300)
            cmd = [str(folder / "suite")]
            info = {"artifact": sha(Path(cmd[0]).read_bytes()),
                    "version": subprocess.check_output(["kova", "--version"], text=True).splitlines()[0]}
        else:
            info, cmd = toolchains.build(base, name)
            if info["sources"] != {k: sha(v.encode()) for k, v in sources.items()}:
                raise ValueError("source changed during build")
    return folder, info, cmd, steps


def launch(name, folder, meter, cmd, fixture):
    from .. import build_cost, toolchains
    args, wanted = fixture
    argv, opts = toolchains.channel(name, args)
    proc, reading = build_cost.timed(meter, [*cmd, *argv], cwd=folder, capture_output=True, timeout=60, **opts)
    if proc.returncode or proc.stderr or proc.stdout != wanted:
        raise ValueError((name, args[0], proc.returncode, proc.stderr[-300:], proc.stdout[:100], wanted[:100]))
    return dict(**reading, output=suite.sha(proc.stdout))


def collect(name, meter, seed, lane, barrier):
    threshold = suite.thresholds(seed)[lane]
    inputs = {key: suite.fixture(seed, key, threshold) for key in suite.NAMES}
    sources = prepare(name)
    with tempfile.TemporaryDirectory() as tmp:
        if barrier:
            barrier.wait(60)
        start = time.monotonic_ns()
        folder, info, cmd, steps = build(Path(tmp), name, sources, meter)
        check = launch(name, folder, meter, cmd, inputs["invoice"])
        stop = time.monotonic_ns()
        if barrier:
            barrier.wait(600)
        runs = {}
        if not lane:
            for task, spec in inputs.items():
                launch(name, folder, meter, cmd, spec)
                runs[task] = [launch(name, folder, meter, cmd, spec) for _ in range(suite.REPEATS)]
        else:
            runs = {key: [launch(name, folder, meter, cmd, spec)] for key, spec in inputs.items()}
    return dict(formatted=sources.get("suite.kova") if name == "Kova" else None, steps=steps, check=check, runs=runs, version=info["version"], artifact=info["artifact"],
                sources={p: suite.sha(s.encode()) for p, s in sources.items()}, threshold=threshold,
                start=start, stop=stop)


def work(pipe, meter, seed, lane, barrier):
    import traceback
    configure(suite.thresholds(seed)[lane])
    from .. import run
    os.environ.update(run.ENV)
    while (name := pipe.recv()) is not None:
        try:
            pipe.send(collect(name, meter, seed, lane, barrier))
        except Exception:
            if barrier:
                barrier.abort()
            pipe.send(traceback.format_exc(limit=8))
