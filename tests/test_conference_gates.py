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

    def test_promoted_table_without_a_run_directory_says_so(self, fake_repo):
        write_costs(fake_repo, {"full4", "full8", "full16", "full32", "bounded289"})
        (fake_repo / "deliverables" / "track_a_returned_validation_summary.csv").write_text("a\n")
        GATES.gate_tables_fresh.run_dir = None
        result = GATES.gate_tables_fresh()
        assert result["status"] == "fail"
        assert "pass --v2-run DIR" in result["error"]
        assert "full16" in result["error"]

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
