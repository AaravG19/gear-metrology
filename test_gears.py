import unittest
from pathlib import Path
from unittest.mock import patch

import gears


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.erp = [dict(gear_id=g, load_id="L", row="A", column=c)
                    for g, c in [("001", "1"), ("002", "3"), ("003", "5")]]
        self.met = [dict(gear_id=g, load_id="L", site=s, stage=stage, helix_um=str(value))
                    for g, s, delta in [("001", "1", 2), ("001", "2", 4),
                                        ("002", "1", 1), ("003", "1", -1)]
                    for stage, value in [("post", 10+delta), ("pre", 10)]]

    def join(self):
        with patch("gears.read", side_effect=[self.erp, self.met]):
            return gears.integrate("erp", "met")

    def test_no_position_effect_despite_unequal_sites(self):
        rows = self.join()
        self.assertEqual([r["change_um"] for r in rows], [3, 1, -1])
        loads = gears.contrast(rows)
        self.assertEqual(loads[0]["gap_um"], 0)
        self.assertIn("Too few", gears.thermal(loads))
        self.assertIn("Provenance unverified", gears.report(rows, loads, False))

    def test_duplicate_erp(self):
        self.erp.append(self.erp[0])
        self.assertRaisesRegex(ValueError, "duplicate", self.join)

    def test_conflicting_slot(self):
        self.erp[1]["column"] = "1"
        self.assertRaisesRegex(ValueError, "occupied", self.join)

    def test_wrong_load(self):
        self.met[0]["load_id"] = "L2"
        self.assertRaisesRegex(ValueError, "unmatched", self.join)

    def test_duplicate_reading(self):
        self.met.append(self.met[0])
        self.assertRaisesRegex(ValueError, "repeated", self.join)

    def test_missing_pair(self):
        self.met.pop()
        self.assertRaisesRegex(ValueError, "unpaired", self.join)

    def test_invalid_value(self):
        self.met[0]["helix_um"] = "nan"
        self.assertRaisesRegex(ValueError, "nonfinite", self.join)

    def test_missing_zone(self):
        self.assertRaisesRegex(ValueError, "comparison zone", gears.contrast, self.join()[:1])

    def test_signs(self):
        self.assertEqual(gears.sign_test([1, 2, 3, 0]), .25)
        self.assertEqual(gears.sign_test([0]), 1)

    def test_demo_files(self):
        root = Path(__file__).parent / "demo"
        rows = gears.integrate(root / "synthetic_erp.csv", root / "synthetic_metrology.csv")
        self.assertEqual((len(rows), sum(r["sites"]*2 for r in rows)), (120, 4320))
        loads = gears.contrast(rows)
        self.assertEqual(len(loads), 12)
        self.assertEqual(sum(r["gap_um"] > 0 for r in loads), 11)
        self.assertEqual(gears.report(rows, loads, True), (root / "report.html").read_text(encoding="utf-8"))
        self.assertRaises(FileExistsError, gears.run, root)

    def test_generator_repeatable(self):
        with patch("gears.write") as output:
            gears.demo(Path("."))
            for call in output.call_args_list:
                path, rows = call.args
                self.assertEqual([{k: str(v) for k, v in r.items()} for r in rows],
                                 list(gears.read(Path(__file__).parent / "demo" / path, "")))
