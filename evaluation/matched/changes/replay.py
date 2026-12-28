"""Bind the new programs and every observed answer to the selected CLI edition."""

from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys

from ..build import sha
from ..development.results import combine, is_digest, need, reading, typical
from . import collect, feedback, portable, workloads


def reemit(threshold):
    """Run in a fresh process. Never swap out the historical emitters in the publisher."""
    from .worker import configure
    from .adapters import prepare
    configure(threshold)
    from .. import ports
    return {n: prepare(n) if n != "Kova" else {"suite.kova": ports.generated(n)} for n in ports.LANGS}


def sources(seed):
    def variant(t):
        data = subprocess.check_output([sys.executable, "-B", "-m", "evaluation.matched.changes.replay", str(t)])
        return json.loads(data)
    return [variant(t) for t in workloads.thresholds(seed)]


def window(row):
    start, end = (datetime.fromisoformat(row[k]) for k in ("started", "finished"))
    need(start.tzinfo == end.tzinfo == timezone.utc and start < end, "invalid timing window")
    return start, end


def check_sources(name, row, files):
    if name == "Kova":
        def compact(text):
            return re.sub(r"[()\s]+", "", text)
        text = row["formatted"]
        need(compact(text) == compact(files["suite.kova"]), "different Kova program")
        files = {"suite.kova": text}
    need(row["sources"] == {p: sha(s.encode()) for p, s in files.items()}, "changed sources for " + name)
    need(is_digest(row["artifact"]), "invalid artifact")


def readings(runs, answers, count):
    need(runs.keys() == answers.keys(), "workload coverage")
    costs = {}
    for key, samples in runs.items():
        need(len(samples) == count and all(row["output"] == answers[key] for row in samples),
             "bad answer or replay count for " + key)
        costs[key] = typical([reading(row) for row in samples])
    return costs


def lane_cost(row, expected, version, compiled):
    need(row["version"] == version and bool(row["steps"]) == compiled, "unexpected toolchain")
    need(row["check"]["output"] == expected, "edit did not take effect")
    recs = [*row["steps"], row["check"]]
    cost = combine(recs)
    need(all(type(row[k]) is int and row[k] > 0 for k in ("start", "stop")) and
         row["stop"] - row["start"] >= sum(r["wall_ns"] for r in recs), "invalid worker interval")
    return cost


def check(name, entry, version, compiled, spec):
    window(entry)
    lanes = entry["lanes"]
    need(len(lanes) == len(spec) == 3, "three distinct builds required")
    costs = []
    for i, (row, (threshold, files, answers)) in enumerate(zip(lanes, spec, strict=True)):
        need(row["threshold"] == threshold, "wrong threshold")
        check_sources(name, row, files[name])
        costs.append(lane_cost(row, answers["invoice"], version, compiled))
        runs = readings(row["runs"], answers, 1 if i else workloads.REPEATS)
        if not i:
            original = runs
    base, left, right = lanes
    need(base["stop"] <= min(left["start"], right["start"]) and
         max(left["start"], right["start"]) < min(left["stop"], right["stop"]), "workers did not overlap")
    need(len({tuple(sorted(row["sources"].items())) for row in lanes}) == len(lanes), "duplicate source")
    elapsed = (max(left["stop"], right["stop"]) - min(left["start"], right["start"])) / 1e6
    single, a, b = costs
    pair = [max(a[0], b[0]), a[1] + b[1], max(a[2], b[2])]
    return dict(clean=single, pair=pair, pairElapsed=elapsed, runs=original, version=version,
                detached=any(step["tool"] == "bazel" for step in base["steps"]))


def convert_mac(obj):
    """The common wait4 timer reports bytes on Darwin."""
    if isinstance(obj, dict):
        if "rss_kib" in obj:
            n = obj["rss_kib"]
            need(type(n) is int and n >= 0, "Mac memory counter")
            obj["rss_kib"] = (n + 1023) // 1024
        else:
            for child in obj.values():
                convert_mac(child)
    elif isinstance(obj, list):
        for child in obj:
            convert_mac(child)


def specification(seed):
    answers = workloads.manifest(seed)
    need(len(set(answers["invoice"])) == 3, "undetectable change")
    return [(t, files, {k: v[i] for k, v in answers.items()})
            for i, (t, files) in enumerate(zip(workloads.thresholds(seed), sources(seed), strict=True))]


def host_match(a, b):
    return all(a[k] == b[k] for k in ("arch", "cpu", "system"))


def diagnostic(name, result, files, good):
    _, edit = feedback.change(name, files)
    need(edit == result["edit"], "wrong broken edit for " + name)
    location = result["location"]
    need(type(result["bytes"]) is int and result["bytes"] >= len(location.encode()) and
         is_digest(result["message"]) and type(result["identifier"]) is bool, "diagnostic evidence")
    need(not location or feedback.clues(location.encode(), edit)["location"] == location,
         "wrong diagnostic location")
    steps = result["steps"]
    commands = good["steps"] or [good["check"]]
    need(0 < len(steps) <= len(commands) and all(
         step["tool"] == expected["tool"] and type(step["exit"]) is int and 0 <= step["exit"] < 256
         for step, expected in zip(steps, commands)), "unexpected probe command")
    need(all(not s["exit"] for s in steps[:-1]) and (steps[-1]["exit"] or len(steps) == len(commands)),
         "incomplete diagnostic probe")
    return dict(rejected=bool(steps[-1]["exit"]), located=bool(location), identifier=result["identifier"],
                cost=combine(steps), stage="build" if good["steps"] else "run")


def attach_feedback(folder, role, rows, machine, files, controls):
    source = (folder / (role + ".json.gz")).read_bytes()
    raw = json.loads(gzip.decompress((folder / f"feedback-{role}.json.gz").read_bytes()))
    need(raw["protocol"] == feedback.identity(source), "different error probe or project")
    if role == "mac":
        convert_mac(raw)
    items = raw["rows"]
    need(items.keys() == rows.keys(), "incomplete error probes")
    finished = []
    for name, item in items.items():
        need(host_match(item["machine"], machine), "different probe host")
        end = datetime.fromisoformat(item["finished"])
        need(end.tzinfo == timezone.utc and end > window(controls[name])[1], "probe predates good build")
        finished.append(end)
        good = controls[name]["lanes"][0]
        rows[name]["probe"] = diagnostic(name, item["result"], files[name][str(good["threshold"])], good)
    return max(finished).isoformat()


def workstation(data, trial, seed, machine, spec, entries):
    need(data["protocol"] == collect.identity(trial, seed), "different suite, seed or edition")
    need(data["rows"].keys() == entries.keys(), "incomplete field")
    rows = {}
    for name, record in data["rows"].items():
        need(host_match(record["machine"], machine), "different workstation")
        info = entries[name]
        rows[name] = check(name, record, info["version"], bool(info["build"]), spec)
    return rows


def secondary(data, role, edition, seed, machine, spec, entries):
    start, end = window(data)
    need(data["edition"] == edition and data["seed"] == seed and
         data["runner"] == sha(Path(portable.__file__).read_bytes()), "wrong portable protocol")
    need(host_match(data["machine"], machine), "secondary host mismatch")
    need("C" in data["rows"] and data["rows"].keys() <= set(portable.NATIVE), "portable field")
    if role == "mac":
        convert_mac(data)
    answers = {key: sha(expected) for key, (_, expected) in portable.cli_inputs(seed)}
    rows = {}
    for name, item in data["rows"].items():
        first, last = window(item)
        need(start <= first < last <= end, "entry outside collection")
        info, cli = entries[name], item["release"]
        need(cli["sources"] == info["sources"] and bool(cli["steps"]) == bool(info["build"]),
             "different portable suite")
        need(isinstance(cli["version"], str) and cli["version"], "missing toolchain")
        row = check(name, item, cli["version"], bool(info["build"]), spec)
        rows[name] = dict(**row, build=combine(cli["steps"]),
                          cli=readings(cli["runs"], answers, workloads.REPEATS))
    return rows


def load(folder, trial, batch, dev, table, builds):
    edition, seed = batch["protocol"]["edition"], dev["seed"]
    spec = specification(seed)
    machines = {role: result["machine"] for role, result in dev["hosts"].items()}
    raw = json.loads(gzip.decompress((folder / "workstation.json.gz").read_bytes()))
    entries = batch["entries"]
    need(batch["model"] == machines["workstation"]["cpu"], "CLI processor mismatch")
    local = workstation(raw, trial, seed, machines["workstation"], spec, entries)
    for name, row in local.items():
        row.update(build=builds[name], cli={t: values[name][:3] for t, values in table["tasks"].items()})
    hosts = dict(workstation=local)
    variants = {}
    for name, record in raw["rows"].items():
        variants[name] = {}
        for lane, (_, files, _) in zip(record["lanes"], spec, strict=True):
            submitted = {"suite.kova": lane["formatted"]} if name == "Kova" else files[name]
            variants[name][str(lane["threshold"])] = submitted
    finished = {"workstation": attach_feedback(folder, "workstation", local, machines["workstation"],
                                               variants, raw["rows"])}
    for role in ("mac", "server"):
        path = folder / (role + ".json.gz")
        if path.is_file():
            need(role in machines, "missing device study")
            data = json.loads(gzip.decompress(path.read_bytes()))
            hosts[role] = secondary(data, role, edition, seed, machines[role], spec, entries)
            finished[role] = attach_feedback(folder, role, hosts[role], machines[role], variants, data["rows"])
    return hosts, finished, variants


if __name__ == "__main__":
    print(json.dumps(reemit(int(sys.argv[1]))))
