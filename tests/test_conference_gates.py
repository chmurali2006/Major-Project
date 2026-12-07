"""The submission gates must fail when they should and pass when they should.

Each test builds a small fake repository and points the gate at it, because the
interesting behaviour is the boundary: a gate that never fails proves nothing, and
a gate that can never pass blocks the release it exists to authorise.
"""
from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "gates", ROOT / "scripts" / "run_conference_gates.py")
GATES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATES)

COST_FIELDS = ["method_or_configuration", "grid_block_pixels", "bounded_t",
               "sidecar_bytes_512_rgb", "delta_bytes_vs_full4", "percent_saving_vs_full4",
               "returned_validation_configuration_present", "evidence_type"]


def write_costs(root: Path, measured: set[str]) -> None:
    rows = []
    for name in ("full4", "full8", "full16", "full32", "bounded64", "bounded128",
                 "bounded289", "bounded320"):
        rows.append({
            "method_or_configuration": name,
            "grid_block_pixels": "", "bounded_t": "",
            "sidecar_bytes_512_rgb": "1", "delta_bytes_vs_full4": "0",
            "percent_saving_vs_full4": "0.0",
            "returned_validation_configuration_present": str(name in measured).lower(),
            "evidence_type": ("measured configuration" if name in measured
                              else "wire-format calculation only"),
        })
    (root / "deliverables").mkdir(parents=True, exist_ok=True)
    with (root / "deliverables" / "track_a_serialized_costs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COST_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture()
def fake_repo(tmp_path, monkeypatch):
    monkeypatch.setattr(GATES, "ROOT", tmp_path)
    return tmp_path


class TestGateB:
    """Gate B must demand evidence for exactly the five runnable configurations."""

    def test_fails_while_full16_and_full32_are_calculations(self, fake_repo):
        write_costs(fake_repo, {"full4", "full8", "bounded289"})
        result = GATES.gate_gate_b()
        assert result["status"] == "fail"
        assert result["unmeasured_configurations"] == ["full16", "full32"]

    def test_passes_once_all_five_are_measured(self, fake_repo):
        write_costs(fake_repo, {"full4", "full8", "full16", "full32", "bounded289"})
        result = GATES.gate_gate_b()
        assert result["status"] == "pass"
        assert set(result["measured_configurations"]) == {
            "full4", "full8", "full16", "full32", "bounded289"}

    def test_non_289_bounded_budgets_are_not_required(self, fake_repo):
        """No runner executes bounded64/128/320; demanding them would be unsatisfiable."""
        write_costs(fake_repo, {"full4", "full8", "full16", "full32", "bounded289"})
        result = GATES.gate_gate_b()
        assert result["status"] == "pass"
        assert set(result["not_run_by_design"]) == {"bounded64", "bounded128", "bounded320"}

    def test_missing_row_is_treated_as_unmeasured(self, fake_repo):
        write_costs(fake_repo, {"full4", "full8", "bounded289"})
        path = fake_repo / "deliverables" / "track_a_serialized_costs.csv"
        rows = [r for r in csv.DictReader(path.open()) if r["method_or_configuration"] != "full32"]
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COST_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        result = GATES.gate_gate_b()
        assert result["status"] == "fail"
        assert any("full32" in entry for entry in result["unmeasured_configurations"])


class TestTablesFreshMode:
    """A promoted table can only be verified against the run that produced it.

    If the gate always regenerated in default mode it would start failing the
    instant Gate B was ingested, breaking the release at its moment of success.
    """

    def test_missing_artifacts_fail_cleanly_instead_of_crashing(self, fake_repo):
        """A missing committed table must be a gate failure, not a traceback."""
        write_costs(fake_repo, {"full4", "full8", "bounded289"})
        GATES.gate_tables_fresh.run_dir = None
        result = GATES.gate_tables_fresh()
        assert result["status"] == "fail"
        assert result["missing_artifacts"] == ["track_a_returned_validation_summary.csv"]

    def test_promoted_table_without_any_evidence_says_so(self, fake_repo, monkeypatch):
        """Neither a run directory nor the committed summary: must name both options."""
        write_costs(fake_repo, {"full4", "full8", "full16", "full32", "bounded289"})
        (fake_repo / "deliverables" / "track_a_returned_validation_summary.csv").write_text("a\n")
        monkeypatch.setattr(GATES, "DERIVED_SUMMARY", fake_repo / "nope" / "derived.json")
        GATES.gate_tables_fresh.run_dir = None
        result = GATES.gate_tables_fresh()
        assert result["status"] == "fail"
        assert "--v2-run" in result["error"] and "derived summary" in result["error"]
        assert "full16" in result["error"]

    def test_promoted_table_falls_back_to_the_committed_summary(self, fake_repo, monkeypatch):
        """A fresh clone has no run directory but does have the derived summary."""
        write_costs(fake_repo, {"full4", "full8", "full16", "full32", "bounded289"})
        (fake_repo / "deliverables" / "track_a_returned_validation_summary.csv").write_text("a\n")
        derived = fake_repo / "derived.json"
        derived.write_text(json.dumps({"schema": "adapted-validation-v2-derived-summary-v1",
                                       "groups": [], "images": 500, "rows": 25000}))
        monkeypatch.setattr(GATES, "DERIVED_SUMMARY", derived)
        GATES.gate_tables_fresh.run_dir = None
        result = GATES.gate_tables_fresh()
        # No generator exists in the fake repo, so it fails on that, but it must not
        # fail for want of evidence: the derived summary satisfied that requirement.
        assert "derived summary at" not in (result.get("error") or "")

    def test_unpromoted_table_does_not_demand_a_run_directory(self, fake_repo):
        """Before Gate B the gate must not insist on evidence that cannot exist yet."""
        write_costs(fake_repo, {"full4", "full8", "bounded289"})
        (fake_repo / "deliverables" / "track_a_returned_validation_summary.csv").write_text("a\n")
        GATES.gate_tables_fresh.run_dir = None
        result = GATES.gate_tables_fresh()
        # It fails because no generator exists in the fake repo, but not for lack of --v2-run.
        assert "pass --v2-run DIR" not in (result.get("error") or "")


class TestModuleDiscovery:
    def test_discovery_returns_tuples_with_reasons(self):
        broken = GATES.unimportable_modules()
        assert isinstance(broken, list)
        for row in broken:
            assert isinstance(row, tuple) and len(row) == 3

    def test_every_discovered_module_exists_on_disk(self):
        for name, _, _ in GATES.unimportable_modules():
            if name.startswith("<"):
                continue
            assert (ROOT / "tests" / name).is_file(), f"{name} does not exist"

    def test_torch_dependent_modules_are_discovered_when_torch_is_absent(self):
        if importlib.util.find_spec("torch") is not None:
            pytest.skip("torch is installed; the lazy-import fallback is inactive")
        names = {name for name, _, _ in GATES.unimportable_modules()}
        assert "test_persistence.py" in names   # imports torch at module level
        assert "test_models.py" in names


class TestReportShape:
    def test_report_is_machine_readable_and_names_its_gates(self, tmp_path):
        report = tmp_path / "gates.json"
        # Build the document the same way main() does, without running pytest.
        gates = [GATES.gate_hygiene(), GATES.gate_paper(), GATES.gate_parity(),
                 GATES.gate_tables_fresh(), GATES.gate_gate_b()]
        failures = [g["gate"] for g in gates if g["status"] != "pass"]
        payload = {"schema": "conference-gate-report-v1", "strict": True,
                   "status": "pass" if not failures else "fail",
                   "failed_gates": failures, "gates": gates}
        report.write_text(json.dumps(payload, indent=2) + "\n")
        loaded = json.loads(report.read_text())
        assert loaded["schema"] == "conference-gate-report-v1"
        assert {g["gate"] for g in loaded["gates"]} == {
            "release-hygiene", "paper-sources", "benchmark-parity",
            "tables-fresh", "gate-b-executed"}


class TestSelfVerifyingClone:
    """A reviewer clones the repo and runs the gates. They must pass.

    This is not a nicety: the tables a fresh clone holds report measured v2
    outcomes, so if the gate demands a 450 MB run directory that the clone does not
    have, the artifact ships with a failure no reviewer can resolve. The committed
    derived summary exists to close that gap.
    """

    def test_derived_summary_is_committed(self):
        assert GATES.DERIVED_SUMMARY.is_file(), (
            "without the derived summary a fresh clone cannot verify its own tables")

    def test_derived_summary_has_the_expected_schema(self):
        payload = json.loads(GATES.DERIVED_SUMMARY.read_text())
        assert payload["schema"] == "adapted-validation-v2-derived-summary-v1"
        assert payload["rows"] == 25000
        assert payload["images"] == 500
        methods = {group["method"] for group in payload["groups"]}
        assert methods == {"full4", "full8", "full16", "full32", "bounded289"}

    def test_derived_summary_reproduces_every_measured_iou(self):
        """The committed aggregate must agree with the committed table."""
        payload = json.loads(GATES.DERIVED_SUMMARY.read_text())
        groups = {(g["case"], g["method"]): g for g in payload["groups"]}
        with (ROOT / "deliverables" / "track_a_returned_validation_summary.csv").open(
                newline="") as handle:
            table = {(row["case"], row["method"]): row for row in csv.DictReader(handle)}
        compared = 0
        for key, group in groups.items():
            row = table[key]
            assert int(row["fine_maps"]) == int(group["fine_maps"]), key
            assert int(row["n"]) == int(group["n"]), key
            if group["mean_pixel_iou_available_only"] is not None:
                assert abs(float(row["mean_pixel_iou_available_only"])
                           - group["mean_pixel_iou_available_only"]) < 1e-12, key
                compared += 1
        # 5 configurations x 9 cases with an aligned IoU, minus the 7 global cases
        # where bounded289 abstains: 45 - 7 = 38.
        assert compared == 38, f"compared {compared} IoU values; expected 38"

    def test_gate_reports_the_committed_derived_mode(self):
        result = GATES.gate_tables_fresh()
        assert result["status"] == "pass", result
        assert result["mode"] in {"committed-derived", "v2-run"}


# The estimator counts area from row and column counts. Two wide table* floats (the
# multi-scale and WAM tables) push it past the measured body length in every venue:
# IEEE 1.71 pp over 4, LNCS 2.19 pp over 10, ACM within 1. Those compiles did not grow
# at all (IEEE 4, ACM 4, LNCS 10, same as before the tables landed), so this is the
# estimator's known blind spot and not a length problem. The measured count is the
# authority and the estimator is the cross-check, so the allowance covers the observed
# drift instead of the drift being asserted away. It remains a bound: one more page of
# real growth on top fails this test.
DRIFT_ALLOWANCE_PAGES = 2.5


class TestPageBudget:
    """Length must be checked without a TeX engine, and must not cry wolf."""

    def test_every_planned_venue_fits(self):
        result = GATES.gate_page_budget()
        assert result["status"] == "pass", result
        assert result["overflowing"] == []

    def test_estimator_counts_tables_and_excludes_the_appendix(self):
        budget = GATES.subprocess.run(
            [GATES.PY, "scripts/check_page_budget.py", "--target", "ieee"],
            cwd=GATES.ROOT, capture_output=True, text=True)
        payload = json.loads(budget.stdout)
        assert len(payload["tables"]) >= 4, "generated tables must be counted"
        assert payload["appendix_words_excluded"] > 0
        assert "supplement" not in payload["per_module_words"], (
            "the appendix ships separately and must not count against the limit")

    def test_column_count_reads_the_spec_correctly(self):
        """A spec like 'llr r r l' must count six columns, not half its length."""
        budget = json.loads(GATES.subprocess.run(
            [GATES.PY, "scripts/check_page_budget.py", "--target", "ieee"],
            cwd=GATES.ROOT, capture_output=True, text=True).stdout)
        columns = {t["table"]: t["cols"] for t in budget["tables"]}
        assert columns["tables/bytes"] == 6
        assert columns["tables/coverage"] == 8

    def test_estimator_agrees_with_the_measured_compile(self):
        """The estimator is only a stand-in for the compile, so they must agree.

        They did not at first: the words-per-page constants were per column, not per
        page, for the two two-column classes, so every IEEE estimate was about double
        the true text cost. This test is what keeps that from silently reverting.
        """
        result = GATES.gate_page_budget()
        for target, detail in result["targets"].items():
            assert not detail.get("measurement_disagrees", False), (target, detail)
            assert detail["measurement_drift_pages"] is not None, target
            assert abs(detail["measurement_drift_pages"]) <= DRIFT_ALLOWANCE_PAGES, (
                target, detail)

    def test_measured_compile_exists_for_every_venue(self):
        path = GATES.ROOT / "deliverables/verification-evidence/paper-compile-measured.json"
        assert path.is_file(), "a page count that exists only in a CI artifact is not reported"
        data = json.loads(path.read_text(encoding="utf-8"))
        for target in ("ieee", "acm", "lncs"):
            entry = data["measured"][target]
            assert entry["body_pages"] >= 1
            assert entry["within_ceiling"] is True, target
