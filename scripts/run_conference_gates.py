#!/usr/bin/env python3
"""Single entry point for every submission gate. Run this before tagging a release.

Gates, in order:

1. ``release-hygiene``  — no tracked pixels/weights/keys/archives (fail-closed).
2. ``paper-sources``    — manuscript structure, refs, banned phrases, number agreement.
3. ``benchmark-parity`` — the committed acceleration benchmark has 0-bit parity.
4. ``tables-fresh``     — regenerating the tables reproduces what is committed.
5. ``pytest``           — the subset of the suite whose fixtures exist in this repo.

``--strict`` additionally requires that a Gate B validation run has already
executed, i.e. that no configuration in the cost table is still labelled
"wire-format calculation only". Use ``--strict`` when cutting the submission tag;
omit it while the pixel run is still pending.

Exit code 0 means every selected gate passed.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

# Modules whose fixtures are not part of the public tree: they read returned
# artifacts (notebooks, map NPZs, prediction JSONs) that were never tracked.
UNRUN_MODULES = [
    "tests/test_adapted_classifier_evaluation.py",
    "tests/test_adversarial_operators.py",
    "tests/test_audited_pipeline.py",
    "tests/test_classifier_impact_notebook.py",
    "tests/test_classifier_impact_return_review.py",
    "tests/test_classifier_return_review.py",
    "tests/test_comparison_results_audit.py",
    "tests/test_diagnostic_constrained_embedding.py",
    "tests/test_diagnostic_correction_controls.py",
    "tests/test_diagnostic_embedding_notebook.py",
    "tests/test_diagnostic_embedding_pilot.py",
    "tests/test_diagnostic_embedding_return_review.py",
    "tests/test_isic_classifier_training.py",
    "tests/test_matched_editguard_return_review.py",
    "tests/test_matched_editguard_validation.py",
    "tests/test_models.py",
    "tests/test_objective_diagnostics.py",
    "tests/test_persistence.py",
    "tests/test_rgb_auth_v2.py",
    "tests/test_study.py",
]


def _run(label: str, argv: list[str]) -> dict:
    process = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
    return {"gate": label, "argv": " ".join(argv), "returncode": process.returncode,
            "status": "pass" if process.returncode == 0 else "fail",
            "stdout_tail": process.stdout.strip().splitlines()[-6:],
            "stderr_tail": process.stderr.strip().splitlines()[-6:]}


def gate_hygiene() -> dict:
    process = subprocess.run([PY, "scripts/check_release_hygiene.py"], cwd=ROOT,
                             capture_output=True, text=True)
    report = json.loads(process.stdout) if process.stdout.strip().startswith("{") else {}
    return {"gate": "release-hygiene", "status": "pass" if process.returncode == 0 else "fail",
            "tracked_files": report.get("tracked_files"), "findings": report.get("findings", [])}


def gate_paper() -> dict:
    process = subprocess.run([PY, "scripts/check_paper_sources.py"], cwd=ROOT,
                             capture_output=True, text=True)
    report = json.loads(process.stdout) if process.stdout.strip().startswith("{") else {}
    return {"gate": "paper-sources", "status": "pass" if process.returncode == 0 else "fail",
            "failures": report.get("failures", {})}


def gate_parity() -> dict:
    payload = json.loads((ROOT / "deliverables/verification-evidence/"
                          "bounded-acceleration-benchmark-v2.json").read_text(encoding="utf-8"))
    parity = payload["parity"]
    clean = not (parity["signing_mismatches"] or parity["verdict_mismatches"]
                 or parity["map_mismatches"] or parity["locator_mismatches"])
    return {"gate": "benchmark-parity", "status": "pass" if clean else "fail", "parity": parity}


def gate_tables_fresh() -> dict:
    """Regenerate into a temp dir and compare with the committed CSVs."""
    import tempfile

    before = {name: (ROOT / "deliverables" / name).read_text(encoding="utf-8")
              for name in ("track_a_serialized_costs.csv", "track_a_returned_validation_summary.csv")}
    with tempfile.TemporaryDirectory() as directory:
        process = subprocess.run(
            [PY, "scripts/build_track_a_conference_tables.py", "--out-dir", directory],
            cwd=ROOT, capture_output=True, text=True)
        if process.returncode:
            return {"gate": "tables-fresh", "status": "fail", "stderr": process.stderr[-600:]}
        after = {name: (Path(directory) / name).read_text(encoding="utf-8") for name in before}
    drifted = [name for name in before if before[name] != after[name]]
    return {"gate": "tables-fresh", "status": "pass" if not drifted else "fail", "drifted": drifted}


def gate_tests() -> dict:
    argv = [PY, "-m", "pytest", "-q"]
    argv += [f"--ignore={name}" for name in UNRUN_MODULES]
    return _run("pytest", argv)


def gate_gate_b() -> dict:
    with (ROOT / "deliverables/track_a_serialized_costs.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    pending = [row["method_or_configuration"] for row in rows
               if row["returned_validation_configuration_present"] == "false"]
    return {"gate": "gate-b-executed", "status": "pass" if not pending else "fail",
            "unmeasured_configurations": pending}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true",
                        help="also require that the Gate B validation run has executed")
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--skip-tests", action="store_true")
    args = parser.parse_args()

    gates = [gate_hygiene(), gate_paper(), gate_parity(), gate_tables_fresh()]
    if not args.skip_tests:
        gates.append(gate_tests())
    if args.strict:
        gates.append(gate_gate_b())

    failures = [gate["gate"] for gate in gates if gate["status"] != "pass"]
    report = {"schema": "conference-gate-report-v1", "strict": args.strict,
              "status": "pass" if not failures else "fail", "failed_gates": failures,
              "gates": gates}
    payload = json.dumps(report, indent=2)
    if args.json_out:
        args.json_out.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
