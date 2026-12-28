"""Collect in the same offline sandbox used for the CLI builds."""

from pathlib import Path
import subprocess
import sys

from .. import upstream


def main():
    work, seed = Path(sys.argv[1]).resolve(strict=True), sys.argv[2]
    box = upstream.sandbox(work, offline=True, scratch=True)
    staged = work / "workstation.partial"
    subprocess.run([*box, "--chdir", upstream.REPO, "--setenv", "PYTHONPATH", ".",
                    sys.executable, "-Bu", "-m", "evaluation.matched.development.collect",
                    "--seed", seed, "--output", staged, "--strict"], check=True)
    staged.replace(work / "workstation.json")


if __name__ == "__main__":
    main()
