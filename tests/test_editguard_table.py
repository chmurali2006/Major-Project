"""Tests for the EditGuard comparison table builder.

Locks the invariants that matter for review: the table reads the recomputed
diagnostic summary, produces one row per operator, and the numbers it writes
match the digest it reads.
"""
from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_editguard_table", ROOT / "scripts" / "build_editguard_table.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

DIGEST = ROOT / "deliverables/verification-evidence/matched-editguard-validation-return-v3/recomputed-diagnostic-summary.json"


def _digest() -> dict:
    return json.loads(DIGEST.read_text(encoding="utf-8"))


class EditGuardTableTests(unittest.TestCase):
    def test_table_has_one_row_per_operator(self):
        digest = _digest()
        table = MODULE.editguard_table(digest)
        row_count = sum(1 for line in table.splitlines() if "&" in line and "\\midrule" not in line and "\\toprule" not in line and "\\bottomrule" not in line and "Operator" not in line)
        assert row_count == len(digest)

    def test_table_labels_and_metrics_match_digest(self):
        digest = _digest()
        table = MODULE.editguard_table(digest)
        for case, block in digest.items():
            op = block["operator_without_embedding"]
            op_acc = op["clean"]["accuracy"] * 100
            op_ba = op["clean"]["balanced_accuracy"] * 100
            # the formatted values must appear in the row
            row_lines = [l for l in table.splitlines() if case.split("_")[0].lower() in l.lower() or l.startswith("intact")]
            joined = " ".join(row_lines)
            assert f"{op_acc:.1f}" in joined, f"op_acc {op_acc:.1f} missing for {case}"
            assert f"{op_ba:.1f}" in joined, f"op_ba {op_ba:.1f} missing for {case}"

    def test_table_is_labelled_and_captioned(self):
        table = MODULE.editguard_table(_digest())
        assert "\\label{tab:editguard}" in table
        assert "\\caption{" in table

    def test_table_has_no_double_backslash_in_superscript(self):
        # ``\\S`` would render as a line break + S, not the section sign.
        table = MODULE.editguard_table(_digest())
        assert "\\\\textsuperscript" not in table
