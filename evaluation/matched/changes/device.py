"""Run all native parts of an edition on a second device with one command."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile


def pack(destination, edition, seed):
    from ..development import ports
    from . import feedback, portable
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "native.zip"
        feedback.pack(source)
        with zipfile.ZipFile(source) as base, zipfile.ZipFile(destination, "x", zipfile.ZIP_DEFLATED) as target:
            for name in base.namelist():
                if name != "manifest.json":
                    target.writestr(name, base.read(name))
            for name in ports.EXT:
                for file in ports.sources(name):
                    path = ports.PROGRAMS / file
                    target.write(path, path.relative_to(ports.REPO))
            target.write(__file__, "__main__.py")
            config = dict(seed=seed, edition=edition, languages=portable.NATIVE)
            target.writestr("edition.json", json.dumps(config))
            target.writestr("manifest.json", json.dumps(digests(target), sort_keys=True))


def digests(bundle):
    return {p: hashlib.sha256(bundle.read(p)).hexdigest() for p in bundle.namelist() if p != "manifest.json"}


def run(work, config, names, role):
    def invoke(module, *args):
        subprocess.run([sys.executable, "-B", "-m", "evaluation.matched." + module, *args], cwd=work, check=True)

    seed = str(config["seed"])
    application = work / "development" / (role + ".json")
    trial = work / "changes" / (role + ".json.gz")
    feedback = trial.with_name("feedback-" + trial.name)
    for path in (application, trial):
        path.parent.mkdir()
    invoke("development.collect", "--seed", seed, "--output", application, "--strict", *names)
    invoke("changes.portable", "--seed", seed, trial, *names)
    invoke("changes.feedback", trial, feedback, "--native")
    return application, trial, feedback


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", help="new output directory")
    parser.add_argument("languages", nargs="*", help="installed languages, C is always included")
    parser.add_argument("--check", action="store_true", help="verify and list this edition without running it")
    args = parser.parse_args()
    with zipfile.ZipFile(sys.argv[0]) as bundle, tempfile.TemporaryDirectory() as tmp:
        if digests(bundle) != json.loads(bundle.read("manifest.json")):
            parser.error("different runner files")
        config = json.loads(bundle.read("edition.json"))
        print("Edition", config["edition"], "seed", config["seed"], "available", ", ".join(config["languages"]), flush=True)
        if args.check:
            return
        if not args.destination or args.destination.exists():
            parser.error("choose a new output directory")
        names = list(dict.fromkeys(["C", *(args.languages or ["Python"])]))
        if not set(names) <= set(config["languages"]):
            parser.error("choose installed languages from the list")
        role = {"Linux": "server", "Darwin": "mac"}.get(platform.system())
        if role is None or (role == "mac" and platform.machine() not in ("arm64", "aarch64")):
            parser.error("use Linux or native Apple silicon")
        work = Path(tmp)
        bundle.extractall(work)
        results = run(work, config, names, role)
        args.destination.mkdir(parents=True)
        for file in results:
            target = args.destination / file.relative_to(work)
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(file, target)
        print("Saved native records in", args.destination)


if __name__ == "__main__":
    main()
