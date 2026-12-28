"""Measure only the commands used to turn ready source files into a runnable suite."""

from contextlib import contextmanager
from contextvars import ContextVar
import os
from pathlib import Path
import shutil
import subprocess
import sys

_active = ContextVar("build_measurement", default=None)


@contextmanager
def recording(meter):
    steps = []
    token = _active.set((meter, steps))
    try:
        yield steps
    finally:
        _active.reset(token)


def timed(meter, args, **options):
    """Use the same fork-to-exit clock as the CLI study. Keep stderr separate."""
    exe = str(args[0])
    if "/" not in exe:
        exe = shutil.which(exe, path=(options.get("env") or os.environ).get("PATH"))
        if not exe:
            raise FileNotFoundError(str(args[0]))
    check = options.pop("check", False)
    capture = options.pop("capture_output", False)
    if capture:
        options["stdout"] = subprocess.PIPE
    p = subprocess.run([meter, exe, *args[1:]], stderr=subprocess.PIPE, **options)
    log, marker, tail = p.stderr.rpartition(b"\nKERN_TIME ")
    if p.returncode or not marker:
        raise RuntimeError(f"could not time {args[0]}: {p.stderr[-500:]!r}")
    start, stop, _, user, system, rss, minor, major, switches, code = map(int, tail.split())
    result = subprocess.CompletedProcess(args, code, p.stdout, log)
    if check and code:
        if log:
            sys.stderr.buffer.write(log)
        result.check_returncode()
    if not capture and log:
        sys.stderr.buffer.write(log)
    if stop <= start or min(user, system, rss) < 0:
        raise ValueError("invalid time or resource reading")
    return result, dict(tool=Path(exe).name, wall_ns=stop-start, user_us=user, system_us=system,
                        rss_kib=rss, minor=minor, major=major, switches=switches)


def invoke(args, **options):
    active = _active.get()
    if active is None or (len(args) == 2 and args[1] == "--version"):
        return subprocess.run(args, **options)
    meter, steps = active
    result, row = timed(meter, args, **options)
    steps.append(row)
    return result
