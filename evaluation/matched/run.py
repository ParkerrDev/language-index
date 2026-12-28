"""Collect the complete local study. Run as a module from the repository root."""

import argparse
from functools import cache
from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import time

from evaluation.observe import Capture
from .build import sha, HERE, LANGS as ORIGINAL
from .ports import CATALOGUE
from .toolchains import LANGS, build, channel, plan
from .ports import EVERY
from .cases import TASKS, cases

TIMER = Path("evaluation/observe/meter.c")
PEAK = Path("evaluation/observe/peak.c")
PEAK_BUILD = "gcc -O2 -static -nostdlib -fno-stack-protector -fno-pie -no-pie".split()
ENV = {
    "GOMAXPROCS": "1",
    "GOFLAGS": "-p=1",
    "DOTNET_PROCESSOR_COUNT": "1",
    "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
    "DOTNET_NOLOGO": "1",
}
FIELDS = "session task block language elapsed_ns cpu_us rss_kib minor major involuntary output_sha256".split()
BLOCKS = 4
COPIES = 4


EDITION = 17
# Edition 11 replaces bawk, an AWK interpreter written in Blood, with Blood itself
# (RETIRED in ports.py). LANGS is the current field; EVERY keeps the retired entries.


FROZEN_PATH = Path(__file__).with_name("frozen.json.gz")
FROZEN_LAST = 16  # Editions up to this one are checked against frozen.json.gz.


@cache
def frozen(edition):
    """The protocol, field, plans and versions an earlier edition measured.

    Ports and toolchains move to new versions between editions. Each earlier
    edition keeps what it measured here, so its archive still validates."""
    data = json.loads(gzip.decompress(FROZEN_PATH.read_bytes()))
    return data[str(edition)]


def field_for(edition):
    if type(edition) is not int or edition not in (*range(1, FROZEN_LAST + 1), EDITION):
        raise ValueError("unknown edition")
    if edition <= FROZEN_LAST:
        return {k: EVERY[k] for k in frozen(edition)["field"]}
    return dict(LANGS)


def schedule(edition=EDITION):
    field = field_for(edition)
    for session in (1, 2):
        rng = random.Random(f"balanced-1/{session}")
        for task in rng.sample(list(TASKS), len(TASKS)):
            for block in range(-1, BLOCKS):
                if block == -1 or block % 2 == 0:
                    order = rng.sample(list(field), len(field))
                else:
                    order = order[::-1]
                data = cases(task) * COPIES
                random.Random(f"inputs-1/{session}/{task}/{block}").shuffle(data)
                args = [str(list(TASKS).index(task)), *(s for s, v in data)]
                wanted = "".join(f"{v}\n" for s, v in data).encode()
                yield session, task, block, order, args, wanted


def protocol(edition=EDITION):
    """The manifest an archive must carry: every script, fixture and port it ran."""
    if edition <= FROZEN_LAST:
        return frozen(edition)["protocol"]
    field = field_for(edition)
    names = (
        "design.md", "build_cost.py", "build.py", "correctness.py", "emit.py", "cases.py", "programs.py", "run.py",
        "expanded.md", "ports.py", "toolchains.py", "drivers.py", "formatted.kova",
        "functional.py", "functional_build.py", "fire.py", "omega.py", "koru.py", "short.py",
        *(f"edition{n}.md" for n in range(3, edition + 1)),
    )
    listed = HERE / "catalogue"
    paths = [HERE / name for name in names] + [listed / "__init__.py"] + [
        listed / (module.__name__.rsplit(".", 1)[1] + ".py")
        for name, module in CATALOGUE.items() if name in field
    ]
    scripts = {str(path.relative_to(HERE)): sha(path.read_bytes()) for path in paths}
    scripts[TIMER.name] = sha(TIMER.read_bytes())
    scripts[PEAK.name] = sha(PEAK.read_bytes())
    return dict(
        columns=FIELDS,
        blocks=BLOCKS,
        copies=COPIES,
        scripts=scripts,
        fixtures={t: sha(json.dumps(cases(t)).encode()) for t in TASKS},
        families=TASKS,
        edition=edition,
        memory="exact peak from VmHWM at exit, one untimed launch per trial",
    )


def launcher(root):
    """Build the peak-memory launcher beside the timer."""
    peak = root / "peak"
    subprocess.run([*PEAK_BUILD, PEAK, "-o", peak], check=True)
    return peak


def resident(peak, command, wanted, **options):
    """Peak resident KiB of one more launch with the same arguments, outside the timing."""
    proc = subprocess.run([peak, *command], capture_output=True, timeout=60, check=True, **options)
    warning, sep, stats = proc.stderr.rpartition(b"\nKERN_PEAK ")
    if not sep or warning or proc.stdout != wanted:
        raise ValueError(("memory launch", command[0], proc.stdout[:90], proc.stderr[:300]))
    value, exact, _, status = map(int, stats.split())
    if status or exact <= 0:
        raise ValueError(("memory launch", command[0], status, exact))
    return value


def collect(root, cpu, revision, tools):
    if set(tools) != set(LANGS):
        raise ValueError("incomplete toolchain set")
    for lang, (info, cmd) in tools.items():
        folder = root / LANGS[lang]
        spec = plan(lang)
        if any(info[key] != v for key, v in spec.items()):
            raise ValueError(lang)
        for file, digest in info["sources"].items():
            if sha((folder / file).read_bytes()) != digest:
                raise ValueError(file)
        if (
            lang == "Scala"
            and sha((folder / "scala-library.jar").read_bytes()) != info["library"]
        ):
            raise ValueError("Scala library changed")
        if sha(Path(cmd[0]).read_bytes()) != info["tool"]:
            raise ValueError("executable changed")
    meta = dict(
        protocol=protocol(),
        revision=revision,
        env=ENV,
        system=platform.platform(),
        cpu=cpu,
        model=next(
            l.split(":")[1].strip()
            for l in Path("/proc/cpuinfo").read_text().splitlines()
            if l.startswith("model name")
        ),
        nice=os.nice(0),
        entries={lang: tool[0] for lang, tool in tools.items()},
    )
    meter = root / "meter"
    subprocess.run(["gcc", "-O2", TIMER, "-o", meter], check=True)
    meta["meter"] = sha(meter.read_bytes())
    peak = launcher(root)
    meta["peak"] = sha(peak.read_bytes())
    host = root / "conditions.json"
    rows = []
    meta["started"] = datetime.now(timezone.utc).isoformat()
    with (
        (root / "trials.jsonl").open("x") as log,
        Capture(host, exclude=[cpu]) as observer,
    ):
        os.sched_setaffinity(0, {cpu})
        for session, task, block, order, args, wanted in schedule():
            for lang in order:
                argv, options = channel(lang, args)
                with observer.trial(lang, task, block):
                    proc = subprocess.run(
                        [meter, *tools[lang][1], *argv],
                        cwd=root / LANGS[lang],
                        capture_output=True,
                        timeout=20,
                        check=True,
                        **options,
                    )
                warning, sep, stats = proc.stderr.rpartition(b"\nKERN_TIME ")
                if not sep or warning or proc.stdout != wanted:
                    raise ValueError(
                        (lang, task, block, proc.stdout[:90], proc.stderr[:300])
                    )
                start, stop, _, user, system, _, minor, major, switches, status = (
                    map(int, stats.split())
                )
                if status or stop <= start:
                    raise ValueError((lang, task, status))
                # The timer's ru_maxrss cannot resolve a small program. Read
                # the exact peak from a second launch that is not timed.
                memory = resident(
                    peak, [*tools[lang][1], *argv], wanted, cwd=root / LANGS[lang], **options
                )
                row = [
                    session,
                    task,
                    block,
                    lang,
                    stop - start,
                    user + system,
                    memory,
                    minor,
                    major,
                    switches,
                    sha(proc.stdout),
                ]
                rows.append(row)
                log.write(json.dumps(row) + "\n")
            log.flush()
            if block == BLOCKS - 1:
                print(session, task, len(rows), time.strftime("%T"), flush=True)
    meta["host"] = {
        k: observer.report[k] for k in ("samples", "risks", "gaps", "review")
    }
    meta["host"]["sha256"] = sha(host.read_bytes())
    meta["finished"] = datetime.now(timezone.utc).isoformat()
    meta["rows"] = rows
    with (root / "trial.json.gz").open("xb") as f:
        f.write(
            gzip.compress(json.dumps(meta, separators=(",", ":")).encode(), mtime=0)
        )


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("--cpu", type=int, required=True)
    cli.add_argument("--revision", required=True)
    opt = cli.parse_args()
    root = opt.folder.resolve()
    root.mkdir(parents=True, exist_ok=False)
    os.environ.update(ENV)
    tools = {lang: build(root, lang) for lang in LANGS}
    collect(root, opt.cpu, opt.revision, tools)


if __name__ == "__main__":
    main()
