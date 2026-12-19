import importlib.util
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "track_a_conference_tables", ROOT / "scripts" / "build_track_a_conference_tables.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TrackACostTests(unittest.TestCase):
    def test_grid_wire_sizes(self):
        self.assertEqual([MODULE.grid_bytes(b) for b in (4, 8, 16, 32)], [524378, 131162, 32858, 8282])

    def test_bounded_wire_sizes(self):
        self.assertEqual([MODULE.bounded_bytes(t) for t in (64, 128, 289, 320)], [4220, 8316, 18620, 20604])

    def test_grid_rejects_unsupported_or_unaligned_inputs(self):
        with self.assertRaises(ValueError):
            MODULE.grid_bytes(12)
        with self.assertRaises(ValueError):
            MODULE.grid_bytes(4, width=510)

    def test_bounded_rejects_out_of_range_t(self):
        for t in (0, 321):
            with self.subTest(t=t), self.assertRaises(ValueError):
                MODULE.bounded_bytes(t)

    def test_return_matrix_is_not_promoted_to_new_results(self):
        analysis = MODULE.read_analysis(ROOT / "deliverables/verification-evidence/adapted-validation500-v1/analysis.json")
        self.assertEqual((analysis["images"], analysis["rows"]), (500, 15000))
        self.assertEqual({row["method"] for row in analysis["groups"]}, {"full4", "full8", "bounded289"})
        self.assertEqual(len(analysis["groups"]), 30)

    def test_cost_table_labels_unmeasured_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "costs.csv"
            MODULE.write_costs(output)
            lines = output.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 9)  # header + 4 grid sizes + 4 t values
            self.assertIn("full16", output.read_text(encoding="utf-8"))
            self.assertIn("wire-format calculation only", output.read_text(encoding="utf-8"))


class TrackAV2AggregationTests(unittest.TestCase):
    def test_v2_run_promotes_full16_and_full32_to_measured(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory) / "run"
            run.mkdir()
            rows = []
            for method, size in (("full4", 524378), ("full8", 131162), ("full16", 32858),
                                 ("full32", 8282), ("bounded289", 18620)):
                for case, available in (("copy32", True), ("jpeg70", method != "bounded289")):
                    for index in range(2):
                        rows.append({
                            "image_id": f"v{index}", "case": case, "method": method,
                            "seconds": 0.5, "evidence_bytes": size,
                            "fine_map_available": available,
                            "pixel_iou": 0.8 if available else None,
                            "missed_pixels": 0 if available else None,
                            "extra_pixels": 10 if available else None,
                        })
            (run / "rows.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            (run / "summary.json").write_text(json.dumps({
                "schema": "adapted-validation-v2-summary", "completed": True,
                "images": 2, "rows": len(rows), "invariant_violations": 0}))
            data = MODULE.read_v2_run(run)
            self.assertEqual({row["method"] for row in data["groups"]},
                             {"full4", "full8", "full16", "full32", "bounded289"})
            output = Path(directory) / "costs.csv"
            MODULE.write_costs(output, {"full4", "full8", "full16", "full32", "bounded289"})
            text = output.read_text(encoding="utf-8")
            self.assertEqual(text.count("measured configuration"), 5)
            # The four configurations that were not run stay explicitly unmeasured.
            self.assertEqual(text.count("wire-format calculation only"), 3)
            for measured in ("full16", "full32"):
                line = next(l for l in text.splitlines() if l.startswith(measured + ","))
                self.assertIn("true,measured configuration", line)

    def test_incomplete_v2_run_is_rejected(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory) / "run"
            run.mkdir()
            (run / "rows.jsonl").write_text("")
            (run / "summary.json").write_text(json.dumps({
                "schema": "adapted-validation-v2-summary", "completed": False,
                "images": 500, "rows": 0, "invariant_violations": 0}))
            with self.assertRaises(ValueError):
                MODULE.read_v2_run(run)


if __name__ == "__main__":
    unittest.main()
