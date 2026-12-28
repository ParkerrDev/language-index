"""Validate retained trials before calculating costs or comparing machines."""

from datetime import datetime
from statistics import fmean, median

from . import collect, fixtures, ports, proof
from .ports import digest

HOSTS = ("workstation", "server", "mac")
LABEL = dict(workstation="Linux workstation", server="Linux server", mac="Apple silicon")
WEIGHTS = dict(feedback=35, runtime=25, source=10, safety=7, strictness=6,
               diagnostics=7, repeatability=5, proof=5)


def need(ok, message):
    if not ok:
        raise ValueError(message)


def reading(row):
    for key in ("wall_ns", "user_us", "system_us", "rss_kib", "minor", "major", "switches"):
        need(type(row[key]) is int and row[key] >= 0, "invalid counter " + key)
    need(row["wall_ns"] > 0, "missing time")
    return (row["wall_ns"] / 1e6, (row["user_us"] + row["system_us"]) / 1000, row["rss_kib"])


def combine(samples):
    rows = [reading(x) for x in samples]
    if not rows:
        return None
    return [sum(r[0] for r in rows), sum(r[1] for r in rows), max(r[2] for r in rows)]


def builds(raw, run):
    need(raw["edition"] == run["protocol"]["edition"] and raw["revision"] == run["revision"],
         "build and run revisions differ")
    need(raw["jobs"] == 1 and raw["entries"].keys() == run["entries"].keys(), "incomplete serial builds")
    result = {}
    for name, info in run["entries"].items():
        rec = raw["entries"][name]
        need(rec["artifact"] == info["artifact"], "different build for " + name)
        need(bool(rec["steps"]) == bool(info["build"]), "build step mismatch for " + name)
        result[name] = combine(rec["steps"])
    return result


def typical(records):
    return [median(col) for col in zip(*records)]


def cost(cycle, name, weight):
    need(cycle["weight"] == weight and
         cycle["output"] == digest(fixtures.answer(collect.SMOKE, weight)), "edit answer")
    build = cycle["build"]
    need((build is not None) == (name in ports.BUILD), "build missing or unexpected")
    return combine(([build] if build else []) + [cycle["check"]])


def feedback(name, rounds):
    need(len(rounds) == collect.ROUNDS, "incomplete edit runs")
    clean, edits, pairs, same = [], [], [], []
    for i, row in enumerate(rounds):
        need(len(row["clean"]) == len(row["artifacts"]) == len(row["pair"]) == 2, "missing worker")
        clean.extend(cost(c, name, 3) for c in row["clean"])
        edits.append(cost(row["edit"], name, 5 + 6 * i))
        both = [cost(c, name, 7 + 6 * i + 2 * j) for j, c in enumerate(row["pair"])]
        need(type(row["pair_ns"]) is int and row["pair_ns"] >= max(c[0] for c in both) * 1e6,
             "pair time below a single worker")
        pairs.append([row["pair_ns"] / 1e6, sum(x[1] for x in both), max(x[2] for x in both)])
        need(all(is_digest(s) for s in row["artifacts"]), "artifact digest")
        same.append(len(set(row["artifacts"])) == 1)
    return dict(clean=typical(clean), edit=typical(edits), pair=typical(pairs),
                identical=sum(same) if name in ports.BUILD else None)


def points(a, c):
    need(a >= 0 and c >= 0, "negative cost")
    return 100 * c / (a + c) if a + c else 50


def compare(row, base):
    return fmean(points(a, b) for a, b in zip(row, base, strict=True))


def is_digest(value):
    return isinstance(value, str) and len(value) == 64 and set(value) <= set("0123456789abcdef")


def entry(name, item, expected):
    need(item["sources"] == ports.identity(name), "source mismatch " + name)
    need(type(item["cross"]) is bool and bool(item["version"]), "missing compiler identity")
    need(item["runs"].keys() == expected.keys(), "incomplete workload set")
    runs = {}
    for k, rows in item["runs"].items():
        need(len(rows) == collect.REPLAYS and all(x["output"] == expected[k] for x in rows),
             "incorrect output or missing replay")
        runs[k] = typical([reading(row) for row in rows])
    reject = item["rejected"]
    need(len(reject) == len(fixtures.REJECT) and all(type(x) is bool for x in reject), "input probes")
    out = dict(runtime=runs, version=item["version"], rejected=sum(reject),
               matched=sum(map(len, item["runs"].values())))
    if item["cross"]:
        need(name == "Metal" and not item["rounds"] and not item["diagnostics"], "foreign compile")
        return out
    probes = item["diagnostics"]
    need(set(probes) == set(collect.DEFECTS), "diagnostics")
    for probe in probes.values():
        reading(probe["cost"])
        need(type(probe["rejected"]) is bool and type(probe["located"]) is bool, "diagnostic result")
        need(probe["stage"] == ("build" if name in ports.BUILD else "run"), "diagnostic stage")
    errors = [reading(probes[k]["cost"])[0] for k in ("typo", "arity") if probes[k]["rejected"]]
    return dict(**out, **feedback(name, item["rounds"]), probes=probes,
                error_ms=median(errors) if len(errors) == 2 else None)


def evidence(name, item, formal):
    probes = item["probes"]

    def caught(key):
        return probes[key]["rejected"] or probes[key]["located"]

    proof_record = formal.get(name)
    if proof_record is not None:
        need(name in proof.TOOLS and proof_record["tool"] == proof.TOOLS[name] and
             is_digest(proof_record["executable"]) and
             proof_record["helper"] == digest(proof.helper(name).encode()) and
             (proof_record["clean"], proof_record["mutant"]) == ("verified", "counterexample"),
             "invalid proof record")
    return dict(
        safety=50 * (item["rejected"] / len(fixtures.REJECT) + caught("bounds")),
        strictness=100 * fmean(caught(k) for k in ("unused", "discard")),
        diagnostics=100 * fmean((p["rejected"] + p["located"]) / 2 for p in
                                (probes["typo"], probes["arity"])),
        repeatability=100 * item["identical"] / collect.ROUNDS if item["identical"] is not None else None,
        proof=100 if proof_record else None,
    )


def totals(components):
    need(components.keys() == WEIGHTS.keys(), "score dimensions")
    earned = sum(WEIGHTS[k] * x for k, x in components.items() if x is not None) / 100
    unknown = sum(WEIGHTS[k] for k, x in components.items() if x is None)
    return dict(score=earned + unknown / 2, low=earned, high=earned + unknown, parts=components)


def machine_result(role, raw, seed, inputs, answers, counts, formal):
    need(role in HOSTS and raw["protocol"] == 1 and raw["seed"] == seed and raw["inputs"] == inputs,
         "incompatible host or inputs")
    need(raw["scripts"] == collect.protocol(), "different runner on " + role)
    cpu = raw["machine"]
    need(cpu["system"].startswith("macOS " if role == "mac" else "Linux "), "operating system")
    if role == "mac":
        need(cpu["arch"] in ("arm64", "aarch64"), "native Apple silicon required")
    elif role == "workstation":
        need(cpu["arch"] == "x86_64", "workstation architecture")
    start, end = [datetime.fromisoformat(raw[k]) for k in ("started", "finished")]
    need(start.utcoffset() == end.utcoffset() and start.tzinfo and
         start.utcoffset().total_seconds() == 0 and start < end, "collection dates")
    entries = raw["entries"]
    need(set(entries) <= set(ports.EXT), "unknown port")
    rows = {n: entry(n, item, answers) for n, item in entries.items() if "missing" not in item}
    need("C" in rows, "missing reference")
    base = rows["C"]
    for name, row in rows.items():
        row["execution"] = fmean(compare(row["runtime"][k], base["runtime"][k]) for k in fixtures.CASES)
        if "clean" in row:
            parts = dict(feedback=fmean(compare(row[k], base[k]) for k in ("clean", "edit", "pair")),
                         runtime=row["execution"], source=compare(counts[name], counts["C"]),
                         **evidence(name, row, formal))
            row.update(totals(parts))
    return dict(machine=cpu, started=raw["started"], finished=raw["finished"], rows=rows,
                missing={n: entries.get(n, {}).get("missing", "not measured") for n in ports.EXT if n not in rows})


def across(hosts, name):
    """Only comparable, complete runs get an aggregate. Each machine contributes once."""
    rows = [hosts.get(role, {}).get("rows", {}).get(name, {}) for role in HOSTS]
    out = dict(devices=sum("score" in x for x in rows), tested=sum("execution" in x for x in rows))
    if out["tested"] == len(HOSTS):
        out["execution"] = fmean(row["execution"] for row in rows)
    if out["devices"] == len(HOSTS):
        parts = {k: (None if any(row["parts"][k] is None for row in rows)
                     else fmean(row["parts"][k] for row in rows)) for k in WEIGHTS}
        out.update(totals(parts))
    return out


def study(archive):
    seed = archive["seed"]
    need(archive["proofs"].keys() <= proof.TOOLS.keys(), "unrecognized proof")
    need(type(seed) is int and 0 <= seed < 2**63, "bad seed")
    inputs, answers = {}, {}
    for k, data in fixtures.inputs(seed):
        inputs[k], answers[k] = digest(data), digest(fixtures.answer(data))
    counts = archive["tokens"]
    need(set(counts) == set(ports.EXT) and all(len(row) == 3 and all(type(x) is int and x > 0 for x in row)
                                             for row in counts.values()), "token counts")
    hosts = {role: machine_result(role, raw, seed, inputs, answers, counts, archive["proofs"])
             for role, raw in archive["hosts"].items()}
    for name in archive["proofs"]:
        need(any("score" in h["rows"].get(name, {}) for h in hosts.values()), "unmatched proof")
    need(hosts and len({(h["machine"]["cpu"], h["started"]) for h in hosts.values()}) == len(hosts),
         "empty or duplicated host")
    return dict(seed=seed, hosts=hosts, aggregate={n: across(hosts, n) for n in ports.EXT},
                weights=WEIGHTS, labels=LABEL, counts=counts, proofs=archive["proofs"])
