"""Coverage, score invariants and negative controls for the development study."""

import unittest

from . import collect, fixtures, ports, results


class Study(unittest.TestCase):
    def test_controls(self):
        self.assertEqual(fixtures.answer(b"sXtrio\ntRiOtrio"), b"3\n")
        self.assertEqual(fixtures.answer(b"eabaca"), b"3\n")
        self.assertEqual(fixtures.answer(b"a\xff\0"), b"238\n")
        self.assertEqual(fixtures.answer(b"d30\n12\n"), b"42\n")
        outputs = {fixtures.answer(collect.SMOKE, w) for w in range(3, 22, 2)}
        self.assertEqual(len(outputs), 10)

    def test_edits(self):
        for name in ports.EXT:
            src = next(iter(ports.sources(name).values()))
            self.assertNotEqual(src, ports.edit(src, 9))
            self.assertNotEqual(src, ports.bounds_probe(name, src)[0])
            for defect in collect.DEFECTS[:-1]:
                self.assertNotEqual(src, ports.inject(name, src, defect)[0])

    def test_comparison(self):
        self.assertEqual(sum(results.WEIGHTS.values()), 100)
        self.assertEqual(results.compare([20, 30, 40], [20, 30, 40]), 50)
        self.assertEqual(results.points(10, 10), results.points(1000, 1000))
        self.assertLess(results.points(50, 10), results.points(10, 10))
        self.assertEqual(results.points(0, 0), 50)
        with self.assertRaises(ValueError):
            results.points(-1, 0)
        with self.assertRaises(ValueError):
            results.reading({"wall_ns": False})

    def test_incomplete_hosts(self):
        def machine(score):
            row = results.totals(dict.fromkeys(results.WEIGHTS, score))
            return {"rows": {"C": dict(**row, execution=score)}}
        hosts = {"workstation": machine(20), "server": machine(70)}
        self.assertNotIn("score", results.across(hosts, "C"))
        hosts["mac"] = {"rows": {"C": {"execution": 90}}}
        partial = results.across(hosts, "C")
        self.assertNotIn("score", partial)
        self.assertEqual(partial["execution"], 60)
        hosts["mac"] = machine(90)
        self.assertEqual(results.across(hosts, "C")["score"], 60)

    def test_no_silent_credit(self):
        item = dict.fromkeys(results.WEIGHTS, 50)
        item["proof"] = None
        score = results.totals(item)
        self.assertEqual(score["high"] - score["low"], results.WEIGHTS["proof"])
        self.assertEqual(score["score"], 50)

    def test_guard_against_archive_mixups(self):
        run = dict(protocol=dict(edition=17), revision="one", entries={"C": {"artifact": "a", "build": "cc"}})
        raw = dict(edition=17, revision="two", jobs=1, entries={"C": {"artifact": "a", "steps": []}})
        with self.assertRaisesRegex(ValueError, "revision"):
            results.builds(raw, run)
        raw["revision"] = "one"
        with self.assertRaisesRegex(ValueError, "step"):
            results.builds(raw, run)
        raw["entries"]["C"]["artifact"] = "changed"
        with self.assertRaisesRegex(ValueError, "different"):
            results.builds(raw, run)
