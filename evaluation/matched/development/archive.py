"""Combine native host records with verified controls and complete source counts."""

import argparse
import gzip
import json
from pathlib import Path

from . import ports, results


def tokens():
    import tiktoken
    enc = [tiktoken.get_encoding(k) for k in ("o200k_base", "cl100k_base", "p50k_base")]
    return {name: [sum(len(codec.encode_ordinary(s)) for s in ports.sources(name).values())
                   for codec in enc] for name in ports.EXT}


def fingerprint():
    files = [ports.HERE / p for p in ("ports.py", "collect.py", "fixtures.py", "proof.py", "results.py", "archive.py")]
    files += [ports.HERE.parent / "build_cost.py", ports.REPO / "evaluation/observe/meter.c"]
    return {p.name: ports.digest(p.read_bytes()) for p in files}


def load(path, edition):
    data = json.loads(gzip.decompress(path.read_bytes()))
    results.need(data["edition"] == edition and data["scripts"] == fingerprint(), "workflow manifest")
    return results.study(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", type=int, required=True)
    parser.add_argument("--proofs", type=Path)
    for host in results.HOSTS:
        parser.add_argument("--" + host, type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    hosts = {k: json.loads(getattr(args, k).read_text()) for k in results.HOSTS if getattr(args, k)}
    if not hosts:
        parser.error("supply at least one native run")
    proofs = json.loads(args.proofs.read_text()) if args.proofs else {}
    data = dict(edition=args.edition, seed=next(iter(hosts.values()))["seed"], hosts=hosts,
                proofs=proofs, tokens=tokens(), scripts=fingerprint())
    results.study(data)
    args.output.write_bytes(gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0))


if __name__ == "__main__":
    main()
