"""The hostile-reviewer gate must not certify itself.

Every bug this file guards against was present in the first version of the gate: a wrong
evidence key, a doubled escape, and an item that passed on a filename. A gate that can
pass on the wrong artifact is worse than no gate, because it is trusted.
"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "submission_gate", ROOT / "scripts" / "check_submission_gate.py")
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


def test_every_item_reports_a_valid_state_and_an_id():
    report = GATE.evaluate()
    assert [entry["id"] for entry in report["items"]] == list(range(1, 13))
    for entry in report["items"]:
        assert entry["state"] in {"pass", "fail", "blocked"}
        assert entry["detail"], entry["item"]


def test_blocked_is_never_counted_as_a_pass():
    report = GATE.evaluate()
    counts = report["counts"]
    assert report["verdict"] != "pass" if counts["blocked"] else True
    if counts["blocked"]:
        assert report["verdict"] != "pass", (
            "a gate with blocked items must not report pass")


def test_verdict_is_incomplete_only_when_nothing_fails():
    report = GATE.evaluate()
    if report["counts"]["fail"] == 0 and report["counts"]["blocked"]:
        assert report["verdict"] == "incomplete"
    if report["counts"]["fail"]:
        assert report["verdict"] == "fail"


def test_nothing_uses_a_doubled_escape_for_a_newline():
    """The exact bug that reported a present limitation as absent."""
    source = (ROOT / "scripts" / "check_submission_gate.py").read_text()
    assert '\\\\n"' not in source, (
        "a doubled escape matches a literal backslash-n, not a line break")
    assert '"cryptographic\\\\nattestation"' not in source


def test_merkle_item_reads_the_key_the_evidence_actually_uses():
    evidence = json.loads((ROOT / "deliverables/verification-evidence/"
                           "merkle-comparator-v1.json").read_text())
    assert "proof_bytes_per_changed_tile" in evidence["summary"]
    assert GATE.check_5_merkle_measured()["state"] == "pass"


def test_dermoscopy_item_requires_a_real_decomposition_not_a_filename():
    """It passed on an unrelated *logit* receipt; it must now require the fields."""
    source = (ROOT / "scripts" / "check_submission_gate.py").read_text()
    assert '"delta_logit_mel"' in source
    assert 'rglob("*logit*.json")' not in source


def test_compilation_item_fails_on_a_recorded_overfull_box(tmp_path, monkeypatch):
    fake = tmp_path / "paper-compile-measured.json"
    fake.write_text(json.dumps({"measured": {
        "ieee": {"body_pages": 4, "ceiling": 6, "within_ceiling": True, "overfull_hboxes": 0},
        "acm": {"body_pages": 3, "ceiling": 10, "within_ceiling": True, "overfull_hboxes": 2},
        "lncs": {"body_pages": 9, "ceiling": 10, "within_ceiling": True, "overfull_hboxes": 0},
    }}))
    monkeypatch.setattr(GATE, "EVIDENCE", tmp_path)
    result = GATE.coeff_check = GATE.check_4_tex_compiles()
    assert result["state"] == "fail"
    assert "overfull" in result["detail"]


def test_written_report_matches_a_fresh_evaluation():
    stored = json.loads((ROOT / "deliverables/GATE_HOSTILE_REVIEWER.json").read_text())
    fresh = GATE.evaluate()
    assert stored["counts"] == fresh["counts"], (
        "deliverables/GATE_HOSTILE_REVIEWER.json is stale; rerun the gate")


class TestMeasuredRunItemsVerifyContent:
    """Items 6 and 7 must read the artefact, not a filename that mentions it.

    Both originally did ``rglob("*multiscale*summary*.json")`` / ``rglob("*wam*...")``.
    Any file with the right name in it satisfied the item, including one written by a
    runner that had collapsed every condition into a single edit -- the exact defect item
    6 exists to catch. These tests pin the content checks that replaced the glob.
    """

    def test_item_6_fails_when_two_conditions_share_a_band(self, tmp_path, monkeypatch):
        rows = []
        for case in ("copy16", "copy32", "copy64", "copy80", "ellipse_inpaint",
                     "multi_patch_3x24"):
            # Deliberate defect: every condition reports the same tile count.
            rows.append({"image_id": "x", "case": case, "method": "full4",
                         "changed_tiles_4px": 20, "fine_map": True, "abstained": False})
        summary = {"images": 500, "invariant_violations": 0}
        monkeypatch.setattr(GATE, "_verified_return", lambda prefix: (summary, rows))
        result = GATE.check_6_multiscale_measured()
        assert result["state"] == "fail"
        assert "identical tile-count band" in result["detail"]

    def test_item_6_fails_on_an_abstention_rule_break(self, tmp_path, monkeypatch):
        rows = [{"image_id": "a", "case": "copy80", "method": "bounded289",
                 "changed_tiles_4px": 441, "fine_map": True, "abstained": False}]
        summary = {"images": 500, "invariant_violations": 0}
        monkeypatch.setattr(GATE, "_verified_return", lambda prefix: (summary, rows))
        result = GATE.check_6_multiscale_measured()
        assert result["state"] == "fail"
        assert "abstention-rule breaks" in result["detail"]

    def test_item_7_fails_on_the_real_fourteen_case_battery(self, tmp_path, monkeypatch):
        """The returned 2026-12-07 WAM export had 14 cases; item 7 must not pass it."""
        rows = [{"cases": {f"c{i}": {"family": "paper_benign"} for i in range(14)}}]
        summary = {"images": 500, "invariant_violations": 0,
                   "fidelity": {"mean_psnr_db": 43.3}}
        monkeypatch.setattr(GATE, "_verified_return", lambda prefix: (summary, rows))
        result = GATE.check_7_wam_measured()
        assert result["state"] == "fail"
        assert "14" in result["detail"] and "15" in result["detail"]

    def test_an_unverified_return_is_blocked_not_passed(self, tmp_path, monkeypatch):
        """No manifest digests, no pass: a filename alone is not evidence."""
        monkeypatch.setattr(GATE, "_verified_return", lambda prefix: None)
        for check in (GATE.check_6_multiscale_measured, GATE.check_7_wam_measured):
            result = check()
            assert result["state"] == "blocked", result
            assert "digest-verified" in result["detail"]
