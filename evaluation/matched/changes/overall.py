"""Overall scores for the measured compiler, runtime, source and tool feedback."""

from math import isfinite
from statistics import fmean

from ..analysis import FAMILIES
from ..development.results import HOSTS, compare, need
from ..score import positions
from . import workloads

# The installed field never enters the weights or the reference costs.
WEIGHTS = dict(project=12, clean=10, pair=10, feedback=8, cli=10, fresh=10, runtime=10,
               source=8, application=2, safety=5, defect=2, diagnostics=2, strictness=4, repeatability=3, proof=4)
LABELS = dict(project="Suite build and test", clean="Fresh build and check", pair="Two simultaneous builds",
              feedback="Application edits", cli="CLI execution", fresh="New programs", runtime="Applications",
              source="Full suite tokens", application="Application tokens", safety="Input and index checks",
              defect="Broken edit", diagnostics="Application diagnostics", strictness="Unused code", repeatability="Identical builds",
              proof="Formal verification")
COMMON = ("project", "clean", "pair", "cli", "fresh", "source", "defect")
GROUPS = {"Development": ("project", "clean", "pair", "feedback"),
          "Execution": ("cli", "fresh", "runtime"), "Source": ("source", "application"),
          "Checks": ("defect", "safety", "diagnostics", "strictness", "repeatability", "proof")}


def totals(parts, keys, missing=()):
    """An unknown observation contributes a range. Never promote the remaining costs."""
    earned = sum(WEIGHTS[k] * parts[k] for k in keys if parts[k] is not None)
    unknown = sum(WEIGHTS[k] for k in keys if parts[k] is None)
    # A detached build server makes both CPU and memory unobservable.
    # Here each affected cost already includes two neutral placeholders.
    partial = sum(WEIGHTS[k] * 2 / 3 for k in keys if k in missing)
    earned -= 50 * partial
    unknown += partial
    total = sum(WEIGHTS[k] for k in keys)
    return dict(low=earned / total, high=(earned + 100 * unknown) / total,
                score=(earned + 50 * unknown) / total, coverage=100 * (total - unknown) / total)


def summarize(parts, missing=()):
    need(parts.keys() == WEIGHTS.keys() and all(parts[k] is not None for k in COMMON), "missing core result")
    need(all(v is None or (type(v) in (int, float) and isfinite(v) and 0 <= v <= 100)
             for v in parts.values()), "invalid component")
    return dict(**totals(parts, WEIGHTS, missing), parts=parts, common=totals(parts, COMMON, missing)["score"],
                partial=list(missing),
                groups={name: totals(parts, keys, missing) for name, keys in GROUPS.items()})


def project(row):
    """Estimate a serial release build plus one checked launch per original program."""
    steps = [*row["cli"].values()]
    if row["build"] is not None:
        steps.append(row["build"])
    return [sum(r[0] for r in steps), sum(r[1] for r in steps), max(r[2] for r in steps)]


def evaluate(name, rows, tokens, apps):
    row, base = rows[name], rows["C"]
    extra = apps.get(name, {})
    parts = dict.fromkeys(WEIGHTS)
    partial = ("project", "clean", "pair") if row.get("detached") else ()
    parts["source"] = compare(tokens[name], tokens["C"])
    probe = row["probe"]
    parts["defect"] = 50 * (probe["identifier"] + probe["located"]) if probe["rejected"] else 0
    for key in ("project", "clean", "pair"):
        a, b = (project(r) if key == "project" else r[key] for r in (row, base))
        parts[key] = (compare(a[:1], b[:1]) + 100) / 3 if key in partial else compare(a, b)
    parts["cli"] = fmean(fmean(compare(row["cli"][t], base["cli"][t]) for t in group)
                         for group in FAMILIES.values())
    execution = {t: compare(row["runs"][t], base["runs"][t]) for t in workloads.NAMES}
    parts["fresh"] = fmean(execution.values())
    if "parts" in extra:
        for key, value in extra["parts"].items():
            parts["application" if key == "source" else key] = value
    elif "execution" in extra:
        parts["runtime"] = extra["execution"]
    cores = None if partial else row["pair"][1] / row["pairElapsed"]
    return dict(**summarize(parts, partial), project=project(row), clean=row["clean"], pair=row["pair"],
                pairCores=cores, programScores=execution,
                pairElapsed=row["pairElapsed"], build=row["build"], runs=row["runs"], version=row["version"],
                tokens=tokens[name], edit=extra.get("edit"), appVersion=extra.get("version"), probe=probe)


def ranks(rows):
    for key, field in (("score", "rank"), ("common", "commonRank")):
        order = positions({n: [r[key]] for n, r in rows.items()})
        for n, r in rows.items():
            r[field] = order[n]
    for name, row in rows.items():
        other = [r for n, r in rows.items() if n != name]
        row["possibleRank"] = [
            1 + sum(round(r["low"], 2) > round(row["high"], 2) for r in other),
            1 + sum(round(r["high"], 2) > round(row["low"], 2) for r in other),
        ]
    return rows


def aggregate(hosts, name):
    """A combined score always means one equal vote per machine on the same work."""
    if not all(name in hosts.get(role, {}) for role in HOSTS):
        return None
    rows = [hosts[role][name] for role in HOSTS]
    # Average bounds as well as midpoints. An absent observation on one host
    # leaves just that host's fraction open in the aggregate.
    def mean(records):
        return {key: fmean(row[key] for row in records) for key in ("low", "high", "score", "coverage")}
    parts = {key: None if any(r["parts"][key] is None for r in rows)
             else fmean(r["parts"][key] for r in rows) for key in WEIGHTS}
    return dict(**mean(rows), common=fmean(r["common"] for r in rows), parts=parts,
                groups={g: mean([r["groups"][g] for r in rows]) for g in GROUPS})


def study(devices, finished, dev, tokens):
    need(sum(WEIGHTS.values()) == 100 and WEIGHTS.keys() == LABELS.keys(), "weights")
    need(sorted(k for group in GROUPS.values() for k in group) == sorted(WEIGHTS), "score group mismatch")
    need(all(len(v) == 3 and all(type(x) is int and x > 0 for x in v) for v in tokens.values()), "source counts")
    hosts = {role: ranks({n: evaluate(n, data, tokens, dev["hosts"][role]["rows"]) for n in data})
             for role, data in devices.items()}
    names = hosts["workstation"]
    combined = ranks({n: a for n in names if (a := aggregate(hosts, n)) is not None})
    labels = dict(workstation="Strixy", server="Jarvis", mac="Mac")
    return dict(version=2, weights=WEIGHTS, labels=LABELS, groups=GROUPS, common=COMMON,
                machines={role: dev["hosts"][role]["machine"] for role in hosts}, devices=labels,
                hosts=hosts, aggregate=combined, finished=finished, seed=dev["seed"],
                workloads={f.__name__: title for f, title in workloads.TASKS.items()},
                cases=sum(len(workloads.examples(dev["seed"], n)) for n in workloads.NAMES),
                thresholds=workloads.thresholds(dev["seed"]), repeats=workloads.REPEATS)
