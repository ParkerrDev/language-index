"""Build native suites with the pinned Alien and Gig compilers."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess

from . import build_cost

ALIEN = "8ea314a3daba37ab68981c2cdf9ee565349fb7b7"
GIG = "7050cb561a91caf38fec17a1878c235f5458bf91"
GIG_VERSION = "0.2.0"
STAGE0 = "016e7c1101e487838bdee03cb565ed08173307e8bdfd47829afbeaa896efd88d"
COMPILER = "79df95c47e3a4e627fa24407bfa095baab326452b12c1f739e56bc324a4aa0f5"
LABEL = f"Alien {ALIEN[:8]} (native O2)"
GIG_LABEL = f"Gig {GIG_VERSION} ({GIG[:8]})"
COMPILE = (
    '(write-file "alien.hex" (xa-chunks-to-hex-safe (cdr '
    '(xa-compile-air-m4b-elf-o2 (xa-obj-read-forms-loop (list "Suite.aln") nil)))))'
)


def required(env):
    if not os.environ.get(env):
        raise ValueError(f"set {env} to the checkout described in edition3.md")
    return Path(os.environ[env]).resolve(strict=True)


def alien(folder):
    root = required("ALIEN_ROOT")
    vm = root / "tools/bootstrap/stage0_vm.c"
    compiler = root / "build/xa_compiler_all.aln"
    for path, digest in ((vm, STAGE0), (compiler, COMPILER)):
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"expected {path.name} from Alien {ALIEN}")
    build_cost.invoke(
        ["cc", "-O2", "-std=c11", "-Wall", "-Wextra", "-o", "stage0", vm, "-lm"],
        cwd=folder,
        check=True,
        timeout=90,
    )
    build_cost.invoke(["./stage0", compiler, COMPILE], cwd=folder, check=True, timeout=600)
    elf = bytes.fromhex((folder / "alien.hex").read_text())
    if not elf.startswith(b"\x7fELF"):
        raise ValueError("expected native Alien executable")
    (folder / "suite").write_bytes(elf)
    (folder / "suite").chmod(0o700)
    return LABEL


def gig(folder):
    root = required("GIG_ROOT")
    binary = root / "zig-out/bin/gig"
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True)
    version = subprocess.check_output([binary, "version"], text=True).strip()
    if head.strip() != GIG or version != GIG_VERSION:
        raise ValueError(f"expected Gig {GIG_VERSION} from {GIG}")
    subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--", "lib", "src", "build.zig"],
        cwd=root,
        check=True,
    )
    build_cost.invoke(
        [
            binary,
            "build-exe",
            "--zig-lib-dir",
            root / "lib",
            "-O",
            "ReleaseFast",
            "-femit-bin=suite",
            "Suite.gig",
        ],
        cwd=folder,
        check=True,
        timeout=300,
    )
    return GIG_LABEL


def build(lang, folder):
    return {"Alien": alien, "Gig": gig}[lang](folder)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("language", choices=["Alien", "Gig"])
    print(build(cli.parse_args().language, Path.cwd()))
