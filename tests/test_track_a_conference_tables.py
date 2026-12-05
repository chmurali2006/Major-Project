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


if __name__ == "__main__":
    unittest.main()
