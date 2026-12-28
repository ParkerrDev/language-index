"""Entries from the agentlanguages.dev catalogue, one module per language.

Every module follows the same interface so the study can build, launch and
count each one the same way:

NAME      tools folder name, and the board name unless DISPLAY gives one
DISPLAY   optional board name
NOTE      one or two plain sentences the site shows beside the entry
KEY       lower-case folder name inside a build root, unique across the field
VERSION   release or commit shown on the board
SOURCE    repository or release page the toolchain came from
REVISION  full commit of that toolchain (or of its release tag)
LICENSE   SPDX identifier of the toolchain
TOOL      path of the launched or compiling executable, relative to its tools folder
DIGEST    sha256 of that executable
ARTIFACT  file in the build folder whose digest identifies the built program
LAUNCH    launch command: "./x" is a file in the build folder, "{tools}/x" a file
          in the tools folder, and a bare first word is found on PATH
RUN_ENV   extra environment the launched program needs (values may use {tools})
INPUT     "argv" (default), or for a language that cannot read process
          arguments, "stdin" or "env": the same argument list then arrives as
          newline-terminated lines on stdin, or in the MATCHED_ARGS variable

kernels() maps every task to its function text, files() maps file names to
text, and build(folder, tools) compiles in folder and returns the launch
command. A relative path in that command is resolved against folder.

Toolchains live in $AGENT_TOOLS/<NAME>/, where NAME is the module's NAME.
"""

from functools import cache
from hashlib import sha256
from importlib import import_module
import os
from pathlib import Path
import shutil
import subprocess

from .. import build_cost

MODULES = (
    "agentica",
    "aicore",
    "ailang",
    "astra",
    "aver",
    "bhc",
    "blood",
    "buildlang",
    "calor",
    "clank",
    "cleverlang",
    "codong",
    "dewdrop",
    "faber",
    "foundation",
    "fstar",
    "goose",
    "goth",
    "h0",
    "hale",
    "hlang",
    "holyc",
    "hot",
    "hv",
    "idris",
    "ilo",
    "intent",
    "kitlang",
    "kujo",
    "lllang",
    "llmlang",
    "lom",
    "lumen",
    "millipede",
    "modula9",
    "mojo",
    "moonbit",
    "nanolang",
    "odin",
    "omega_cathedral",
    "prove",
    "quod",
    "raptor",
    "rattle",
    "semaprax",
    "sigil",
    "sweat",
    "tacit",
    "truss",
    "ultra",
    "ultraviolet",
    "vera",
    "vibelang",
    "vlang",
    "vow",
    "with_lang",
    "zed",
)


def tools(module):
    root = os.environ.get("AGENT_TOOLS")
    if not root:
        raise ValueError("set AGENT_TOOLS to the catalogue toolchains folder")
    folder = Path(root).resolve(strict=True) / module.NAME
    verify(folder / module.TOOL, module.DIGEST, f"{module.NAME} {module.VERSION}")
    return folder


@cache
def verify(exe, digest, label):
    """Check a tool once per process. The timed loop asks for it before every launch, and
    reading a compiler of many megabytes there would empty the caches for that entry alone."""
    if sha256(exe.read_bytes()).hexdigest() != digest:
        raise ValueError(f"expected {label} at {exe}")


def deliver(channel, args):
    """Return argv, stdin bytes and extra environment for one launch."""
    text = "".join(f"{a}\n" for a in args)
    if channel == "argv":
        return args, b"", {}
    if channel == "stdin":
        return [], text.encode(), {}
    if channel == "env":
        return [], b"", {"MATCHED_ARGS": text}
    raise ValueError(channel)


def command(module, folder, kit):
    """Expand LAUNCH for one build folder and verified tools folder."""
    out = []
    for i, part in enumerate(module.LAUNCH):
        if "{tools}" in part:
            part = part.format(tools=kit)
        elif part.startswith("./"):
            part = str(Path(folder) / part[2:])
        elif i == 0:
            part = shutil.which(part) or part
        out.append(part)
    if not Path(out[0]).is_absolute():
        raise ValueError(f"cannot find {out[0]} for {module.NAME}")
    return out


def run_env(module, folder):
    return {k: v.format(tools=folder) for k, v in getattr(module, "RUN_ENV", {}).items()}


def step(args, cwd, env=None, timeout=900):
    """Run one build step quietly and fail loudly."""
    proc = build_cost.invoke(
        [str(a) for a in args],
        cwd=cwd,
        env={**os.environ, **(env or {})},
        capture_output=True,
        timeout=timeout,
        stdin=subprocess.DEVNULL,
    )
    if proc.returncode:
        tail = (proc.stdout + proc.stderr).decode(errors="replace")[-3000:]
        raise RuntimeError(f"{args[0]} failed with {proc.returncode}:\n{tail}")
    return proc.stdout.decode(errors="replace")


def source(module):
    """All program text, in file order, for token counts and the published source."""
    return "\n".join(module.files().values())


def display(module):
    """Board name: DISPLAY when a module sets one, else NAME."""
    return getattr(module, "DISPLAY", module.NAME)


def load():
    out = {}
    for name in MODULES:
        module = import_module(f"{__name__}.{name}")
        if not getattr(module, "NOTE", ""):
            raise ValueError(f"{name} has no NOTE")
        out[display(module)] = module
    return out
