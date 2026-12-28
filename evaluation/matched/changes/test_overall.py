"""Independent answers, coverage, failure modes and machine aggregation."""

from copy import deepcopy
import unittest

from . import feedback, overall, replay, workloads as suite
from ..development.results import compare


class Programs(unittest.TestCase):
    def test_references(self):
        for seed in (0, 17, 2**32 - 1):
            for f in suite.TASKS:
                key = f.__name__
                for s in suite.examples(seed, key):
                    expected = suite.oracle(key, s, 113)
                    self.assertEqual(f(int(s) if f is suite.invoice else s.encode()), expected, (key, s))
            hashes = suite.manifest(seed)
            self.assertEqual(len(set(hashes.pop("invoice"))), 3)
            self.assertTrue(all(len(set(v)) == 1 for v in hashes.values()))
        self.assertNotEqual(suite.manifest(17), suite.manifest(0))

    def test_boundaries(self):
        self.assertEqual(suite.route(b"DUU"), -1)
        self.assertEqual(suite.route(b"DDUSDU"), 1)
        self.assertEqual(suite.frames(b"1x2aa"), 2)
        self.assertEqual(suite.frames(b"1x3aa"), -1)
        self.assertEqual(suite.frames(b"0"), -1)
        self.assertEqual(suite.cache_trace(b"aiaa"), 3)
        self.assertEqual(suite.alerts(b"777766777"), 2)
        self.assertEqual(suite.dispatch_queue(b"941"), 7)

    def test_stale_build(self):
        expected = suite.manifest(15)["invoice"]
        row = dict(version="test", steps=[], check=dict(output=expected[0]))
        with self.assertRaisesRegex(ValueError, "edit"):
            replay.lane_cost(row, expected[1], "test", False)
        with self.assertRaisesRegex(ValueError, "toolchain"):
            replay.lane_cost(row, expected[0], "test", True)
        with self.assertRaisesRegex(ValueError, "answer"):
            replay.readings({"invoice": [row["check"]]}, {"invoice": expected[2]}, 1)
        with self.assertRaisesRegex(ValueError, "coverage"):
            replay.readings({}, {"invoice": expected[2]}, 1)
        with self.assertRaisesRegex(ValueError, "sources"):
            replay.check_sources("C", {"sources": {"a": "abc"}}, {"a": "def"})

    def test_native_units(self):
        raw = {"lanes": [{"steps": [{"rss_kib": 2049}]}]}
        sample = deepcopy(raw)
        replay.convert_mac(sample)
        self.assertEqual(sample["lanes"][0]["steps"][0]["rss_kib"], 3)
        self.assertFalse(replay.host_match(dict(cpu="test", arch="arm64", system="macOS"),
                                            dict(cpu="test", arch="x86_64", system="macOS")))

    def test_bad_edit(self):
        files = {"Suite.rs": "fn cost() {\n    if n <= 113_i64 { return 113_i64 }\n}"}
        edited, mark = feedback.change("Rust", files)
        self.assertEqual(edited["Suite.rs"], files["Suite.rs"].replace("113_i64", "missingrate", 1))
        self.assertEqual(mark["line"], 2)
        clues = feedback.clues(b"Suite.rs:2:6 unknown missingrate", mark)
        self.assertTrue(clues["identifier"])
        self.assertEqual(clues["location"], "Suite.rs:2")
        self.assertEqual(feedback.clues(b"Suite.rs:22:2", mark)["location"], "")
        step = dict(tool="cargo", exit=101, wall_ns=1000000, user_us=10, system_us=15,
                    rss_kib=1024, minor=0, major=0, switches=0)
        base = dict(steps=[dict(tool="cargo")])
        record = dict(**clues, edit=mark, steps=[step])
        answer = replay.diagnostic("Rust", record, files, base)
        self.assertEqual(answer["cost"], [1, 0.025, 1024])
        self.assertTrue(answer["rejected"] and answer["located"])
        with self.assertRaisesRegex(ValueError, "location"):
            replay.diagnostic("Rust", dict(record, location="Suite.rs:3"), files, base)
        with self.assertRaisesRegex(ValueError, "command"):
            replay.diagnostic("Rust", dict(record, steps=[dict(step, tool="echo")]), files, base)

    def test_all_edits(self):
        files, _, _ = replay.sources(17)
        for name, sources in files.items():
            edited, mark = feedback.change(name, sources)
            self.assertIn(feedback.MARK, edited[mark["file"]])
            self.assertEqual([f for f in sources if sources[f] != edited[f]], [mark["file"]])


class Overall(unittest.TestCase):
    def test_fixed_weights(self):
        self.assertEqual(sum(overall.WEIGHTS.values()), 100)
        self.assertEqual(sum(overall.WEIGHTS[k] for k in overall.GROUPS["Development"]), 40)
        self.assertEqual(sum(overall.WEIGHTS[k] for k in overall.GROUPS["Source"]), 10)
        self.assertEqual(compare([5, 50, 500], [5, 50, 500]), 50)
        self.assertLess(compare([5, 100, 500], [5, 50, 500]), 50)
        parts = dict.fromkeys(overall.WEIGHTS, 50)
        base = overall.summarize(parts)
        self.assertEqual((base["low"], base["high"], base["coverage"]), (50, 50, 100))
        for key, w in overall.WEIGHTS.items():
            better = overall.summarize({**parts, key: 100})
            self.assertGreater(better["score"], 50)
            self.assertLess(better["score"], 50 + w/2)
            self.assertTrue(overall.dominates(better["groups"], base["groups"]))

    def test_partial_evidence(self):
        parts = dict.fromkeys(overall.WEIGHTS, 50)
        parts["proof"] = None
        unknown = overall.summarize(parts)
        failed = overall.summarize(dict(parts, proof=0))
        self.assertEqual(unknown["low"], failed["score"])
        self.assertEqual(unknown["high"], overall.summarize(dict(parts, proof=100))["score"])
        self.assertLess(unknown["coverage"], failed["coverage"])
        self.assertEqual(unknown["common"], failed["common"])
        detached = overall.summarize(parts, ["pair"])
        self.assertAlmostEqual(detached["coverage"], unknown["coverage"] - 2 * overall.WEIGHTS["pair"] / 3)
        self.assertAlmostEqual(detached["score"], unknown["score"])
        for bad in (None, -1, 101, float("nan"), True):
            with self.assertRaises(ValueError):
                overall.summarize(dict(parts, pair=bad))

    def test_balance_and_uncertainty(self):
        flat = dict.fromkeys(overall.WEIGHTS, 50)
        # Same weighted mean as flat, with an uneven split.
        uneven = {**flat, "clean": 100, "pair": 100, **dict.fromkeys(overall.GROUPS["Checks"], 0)}
        rows = overall.sensitivity({"balanced": overall.summarize(flat), "uneven": overall.summarize(uneven),
                                    "open": overall.summarize(dict(flat, proof=None)),
                                    "slow": overall.summarize(dict(flat, speed=40))})
        self.assertLess(rows["uneven"]["score"], 50)
        self.assertEqual(rows["uneven"]["omitRank"]["Checks"], 1)
        self.assertEqual(rows["open"]["dominatedBy"], [])
        self.assertEqual(rows["slow"]["dominatedBy"], ["balanced"])
        self.assertEqual(rows["balanced"]["rank"], rows["open"]["rank"])
        for limit in (0, 100):
            self.assertEqual(overall.summarize(dict.fromkeys(flat, limit))["score"], limit)

    def test_devices(self):
        def row(score):
            return overall.summarize(dict.fromkeys(overall.WEIGHTS, score))
        hosts = {"workstation": {"C": row(10)}, "mac": {"C": row(80)}}
        self.assertIsNone(overall.aggregate(hosts, "C"))
        hosts["server"] = {"C": row(30)}
        self.assertEqual(overall.aggregate(hosts, "C")["score"], 40)
        self.assertIsNone(overall.aggregate(hosts, "Python"))
        hosts["mac"]["C"] = overall.summarize(dict(dict.fromkeys(overall.WEIGHTS, 80), proof=None))
        mixed = overall.aggregate(hosts, "C")
        self.assertIsNone(mixed["parts"]["proof"])
        self.assertAlmostEqual(mixed["high"] - mixed["low"], (hosts["mac"]["C"]["high"] - hosts["mac"]["C"]["low"]) / 3)
        self.assertAlmostEqual(mixed["coverage"], 100 - overall.WEIGHTS["proof"] / 3)

    def test_interpreter_and_ties(self):
        row = dict(cli=dict(one=[1, 2, 3], two=[5, 2, 1]), build=None)
        self.assertEqual(overall.project(row), [6, 4, 3])
        self.assertEqual(overall.project(dict(row, build=[10, 8, 2])), [16, 12, 3])
        rows = overall.ranks({name: dict(score=x, common=x, low=x, high=x)
                              for name, x in zip("abc", [68.301, 68.302, 45])})
        self.assertEqual([r["rank"] for r in rows.values()], [1, 1, 3])
        self.assertEqual(rows["b"]["possibleRank"], [1, 1])
        rows["b"].update(low=42, high=94.604)
        overall.ranks(rows)
        self.assertEqual(rows["a"]["possibleRank"], [1, 2])
        self.assertEqual(rows["b"]["possibleRank"], [1, 3])
        self.assertEqual(rows["c"]["possibleRank"], [2, 3])
