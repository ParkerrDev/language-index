"""Pack source, the timer and (optionally) a native Metal stream for a second host."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from . import ports
from .collect import METER


def pack(path, cross=None):
    items = [METER, ports.HERE.parent / "build_cost.py",
             *(ports.HERE / f"{file}.py" for file in ("__init__", "collect", "fixtures", "ports")),
             *(ports.PROGRAMS / p for name in ports.EXT for p in ports.sources(name))]
    with ZipFile(path, "x", compression=ZIP_DEFLATED) as archive:
        for p in sorted(items):
            archive.write(p, p.relative_to(ports.REPO))
        for package in ("evaluation", "evaluation/matched"):
            archive.writestr(package + "/__init__.py", "")
        if cross:
            archive.write(cross, "metal-stream")
        manifest = {f: ports.digest(archive.read(f)) for f in archive.namelist()}
        archive.writestr("manifest.json", json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cross-metal", type=Path)
    args = parser.parse_args()
    pack(args.output, args.cross_metal)
