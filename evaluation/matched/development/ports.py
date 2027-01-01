"""Public source and build recipes for complete applications."""

import hashlib
import os
from pathlib import Path
import platform
import shutil
import sys

HERE = Path(__file__).resolve().parent
PROGRAMS = HERE / "programs"
REPO = HERE.parents[2]
EXT = {"C": "c", "C++": "cpp", "Rust": "rs", "Go": "go", "Swift": "swift",
       "Python": "py", "JavaScript": "js", "Blood": "blood", "Metal": "metl", "Sweat": "swt"}
EXTRA = {"Rust": ("Cargo.toml", "Cargo.lock"), "Blood": ("package.blood",)}
BUILD = {
    "C": "cc -O3 suite.c -o suite",
    "C++": "c++ -std=c++17 -O3 suite.cpp -o suite",
    "Rust": "cargo build --offline --locked --release",
    "Go": "go build -o suite suite.go",
    "Swift": "swiftc -O suite.swift -o suite",
    "Blood": "blood build --release -o suite",
    "Metal": "python3 -B -m native.stream.build suite.metl --target x86_64-linux --input-limit 4194305 --output-limit 32 -o suite",
    "Sweat": "sweat build suite.swt --release --strip --forbid-unsafe --no-cache --human -o suite",
}
RUN = {"Rust": "./target/release/suite", "JavaScript": "node suite.js", "Python": "python3 suite.py"}
# Each bad edit targets the same audio branch in a program that has passed its controls.
UNUSED = {
    "C": "int64_t unused = prior;", "C++": "int64_t unused = prior;",
    "Python": "unused = prior", "JavaScript": "const unused = prior;",
    "Rust": "let unused = prior;", "Go": "unused := prior", "Swift": "let unused = prior",
    "Blood": "let unused: i64 = prior", "Metal": "let unused = prior;", "Sweat": "let unused = prior",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources(name):
    paths = ("suite." + EXT[name], *EXTRA.get(name, ()))
    return {p: (PROGRAMS / p).read_text() for p in paths}


def identity(name):
    return {p: digest(src.encode()) for p, src in sources(name).items()}


def edit(text, weight):
    changed = text.replace("3 * x + y", f"{weight} * x + y").replace("3*x + y", f"{weight}*x + y")
    if text == changed or changed.count("/ 4") != 1:
        raise ValueError("missing audio edit")
    return changed.replace("/ 4", f"/ {weight + 1}")


def inject(name, text, defect):
    expr = "smooth(x, prior)"
    if text.count(expr) != 1:
        raise ValueError("cannot locate audio call")
    line = next(line for line in text.splitlines() if expr in line)
    indent = line[:len(line) - len(line.lstrip())]
    discarded = "prior + 1" + (";" if name in ("C", "C++", "JavaScript", "Rust", "Metal") else "")
    replace = {"typo": line.replace(expr, "smoth(x, prior)"),
               "arity": line.replace(expr, "smooth(x)"),
               "unused": indent + UNUSED[name] + "\n" + line,
               "discard": indent + discarded + "\n" + line}
    return text.replace(line, replace[defect]), text.splitlines().index(line) + 1


def commands(name, cross):
    build = BUILD.get(name, "").split()
    run = RUN.get(name, "./suite").split()
    if name == "Metal":
        if cross:
            return [], run, None
        if platform.system() != "Linux" or platform.machine() != "x86_64" or not (REPO / "metal-cross").is_file():
            raise FileNotFoundError("native stream builder")
        build[0] = sys.executable
        return build, run, None
    if name == "Blood" and os.getenv("AGENT_TOOLS"):
        build[0] = str(Path(os.environ["AGENT_TOOLS"]) / "Blood/blood")
    if name == "Sweat" and os.getenv("AGENT_TOOLS"):
        candidate = Path(os.environ["AGENT_TOOLS"]) / "Sweat/bin/sweat"
        if candidate.is_file():
            build[0] = str(candidate)
    if name == "Python":
        run[0] = sys.executable
    tool = (build or run)[0]
    if not shutil.which(tool):
        raise FileNotFoundError(Path(tool).name)
    version = {"Go": ["go", "version"], "Rust": ["rustc", "--version"]}.get(name, [tool, "--version"])
    return build, run, version


def bounds_probe(name, text):
    # Never execute an invalid C or C++ access. Check what the build catches.
    if name == "Rust":
        old, new = "counts.get_mut(usize::from(byte))?", "counts.get_mut(256)?"
    else:
        old = "counts[x.to_u64()]" if name == "Blood" else "counts[x]"
        new = "counts[256]"
    line = text[:text.index(old)].count("\n") + 1
    return text.replace(old, new, 1), line
