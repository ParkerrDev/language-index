"""Compute the published study from the trial archives in data/."""

import gzip
import json
from pathlib import Path

from . import correctness, robustness, score, startup, volume
from .analysis import FAMILIES, fold
from .ports import CATALOGUE
from .report import latest, positions, require, rounded
from .run import BLOCKS, EDITION, TASKS, schedule
from .tokens import ENCODINGS, extend
from .toolchains import LANGS

DATA = Path("data")
RUNS = DATA / "runs"
COMPANIONS = (("startup", startup), ("correctness", correctness), ("volume", volume))
FOLDERS = {"startup": DATA / "startup", "correctness": DATA / "checks", "volume": DATA / "volume"}


def estimated_pass(tasks, builds):
    """One clean build plus one sequential launch per program, in milliseconds."""
    require(tasks.keys() == TASKS.keys(), "missing program in build and test estimate")
    estimates = {}
    for name, build in builds.items():
        tests = [row[name][0] for row in tasks.values()]
        if any(t is None for t in tests):
            estimates[name] = None
            continue
        elapsed = sum(tests)
        estimates[name] = [elapsed, elapsed + (build[0] if build else 0)]
    return estimates


def study():
    """Validate every archive, then fold the current edition into one table."""
    data, history = latest(sorted(RUNS.glob("*.json.gz")))
    require(data["protocol"].get("edition") == EDITION, "missing current field")
    table = fold(data["rows"], compare_all=True)
    table.pop("pairs")
    extend(table)
    name = next(iter(history))
    payload = dict(
        **rounded(table),
        encodings=ENCODINGS,
        programs=FAMILIES,
        history=history,
        measured=2 * BLOCKS * len(TASKS) * len(LANGS),
        batch=len(next(schedule())[4]) - 1,
        launches=len(data["rows"]),
        cpu=data["cpu"],
        model=data["model"],
        versions={n: info["version"] for n, info in data["entries"].items()},
        host=data["host"],
        notes={n: module.NOTE for n, module in CATALOGUE.items()},
        excluded=json.loads((Path(__file__).parent / "catalogue/excluded.json").read_text()),
    )
    payload["index"] = score.index(table["tasks"])
    payload["ranks"] = score.positions(payload["index"]["overall"])
    payload["elapsedRanks"] = positions(payload["overall"])
    payload["robustness"] = robustness.ranks(data["rows"], table["tasks"])
    if EDITION >= 17:
        from .development import archive, results
        previous = next(k for k, v in history.items() if v["edition"] == EDITION - 1)
        former = json.loads(gzip.decompress((RUNS / previous).read_bytes()))["entries"]
        payload["versionChanges"] = sorted(n for n, v in payload["versions"].items()
                                           if former.get(n, {}).get("version") != v)
        raw = json.loads((DATA / "builds" / f"{EDITION}.json").read_text())
        payload["builds"] = results.builds(raw, data)
        payload["estimatedPass"] = estimated_pass(table["tasks"], payload["builds"])
        path = DATA / "development" / f"{EDITION}.json.gz"
        require(path.is_file(), "missing development trials")
        payload["development"] = archive.load(path, EDITION)
    for key, module in COMPANIONS:
        path = FOLDERS[key] / name
        if EDITION >= 17 and key in ("correctness", "startup"):
            require(path.is_file(), "missing companion archive " + key)
        payload[key] = (
            module.validate(path.read_bytes(), data, history[name]["sha256"])
            if path.is_file()
            else None
        )
    if EDITION >= 17:
        from .changes import overall, replay
        devices, finished, sources = replay.load(DATA / "changes" / str(EDITION), (RUNS / name).read_bytes(),
                                                 data, payload["development"], table, payload["builds"])
        payload["changeSources"] = sources
        payload["agentic"] = overall.study(devices, finished, payload["development"], table, payload["startup"]["ms"])
    return payload


if __name__ == "__main__":
    result = study()
    print("valid edition", EDITION, len(result["overall"]), "languages", result["launches"], "launches")
