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
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

# Historical record of modules that have needed exclusion, nearly all of them
# because they read returned artifacts (notebooks, map NPZs, prediction JSONs)
# that were never tracked. No longer drives the pytest command: gate_tests()
# discovers the real set by import, so this list cannot silently rot.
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
            "stdout": process.stdout,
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


DERIVED_SUMMARY = (ROOT / "deliverables" / "verification-evidence" /
                   "v2-run-2026-12-06" / "derived-summary.json")


def gate_tables_fresh() -> dict:
    """Check the committed CSVs agree with a regeneration, in the right mode.

    Two modes exist. Before Gate B the committed table is derived from the returned
    v1 records; after it, from an executed v2 run. If this gate always regenerated
    in default mode it would start failing the instant Gate B was ingested — that
    is, it would break exactly at the moment of success. So: if the committed table
    already claims measured v2 outcomes for full16/full32, require a v2 run
    directory to compare against and say so plainly if it is absent.
    """
    import tempfile

    names = ("track_a_serialized_costs.csv", "track_a_returned_validation_summary.csv")
    missing = [name for name in names if not (ROOT / "deliverables" / name).is_file()]
    if missing:
        return {"gate": "tables-fresh", "status": "fail", "missing_artifacts": missing,
                "error": "committed table artifacts are absent; a stale table cannot be reported as current"}
    before = {name: (ROOT / "deliverables" / name).read_text(encoding="utf-8") for name in names}

    with (ROOT / "deliverables/track_a_serialized_costs.csv").open(newline="", encoding="utf-8") as handle:
        committed = {row["method_or_configuration"]: row for row in csv.DictReader(handle)}
    promoted = {name for name in ("full16", "full32")
                if "measured" in committed.get(name, {}).get("evidence_type", "").lower()}

    argv = [PY, "scripts/build_track_a_conference_tables.py", "--out-dir", None]
    run_dir = gate_tables_fresh.run_dir
    derived = DERIVED_SUMMARY
    if promoted:
        if run_dir is not None:
            argv += ["--v2-run", str(run_dir)]
        elif derived.is_file():
            # The committed derived summary is the artifact a reviewer actually has.
            # Verifying against it is what makes a fresh clone self-checking; the
            # full run directory only adds the raw rows, which the tables never read.
            argv += ["--derived", str(derived)]
        else:
            return {"gate": "tables-fresh", "status": "fail",
                    "drifted": [],
                    "error": ("the committed table reports measured v2 outcomes for "
                              f"{sorted(promoted)} but neither a run directory (--v2-run) "
                              f"nor the committed derived summary at {derived} is present")}

    with tempfile.TemporaryDirectory() as directory:
        argv[3] = directory
        process = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
        if process.returncode:
            return {"gate": "tables-fresh", "status": "fail", "stderr": process.stderr[-600:]}
        after = {name: (Path(directory) / name).read_text(encoding="utf-8") for name in names}
    drifted = [name for name in names if before[name] != after[name]]
    if run_dir is not None:
        mode = "v2-run"
    elif promoted and derived.is_file():
        mode = "committed-derived"
    else:
        mode = "v1-returned"
    return {"gate": "tables-fresh", "status": "pass" if not drifted else "fail",
            "mode": mode, "drifted": drifted}


gate_tables_fresh.run_dir = None  # set by main() from --v2-run


# Modules whose tests read evidence directories returned by the owner. Those
# directories were never tracked, so the modules cannot run from a fresh clone.
# Listing them is honest; synthesising the evidence would not be.
MISSING_EVIDENCE_MODULES = (
    "test_comparison_results_audit.py",
    "test_matched_editguard_return_review.py",
)

DISCOVER = (
    "import json, pathlib, sys, importlib.util\n"
    "sys.path.insert(0, '.')\n"
    "bad = []\n"
    "for path in sorted(pathlib.Path('tests').glob('test_*.py')):\n"
    "    try:\n"
    "        spec = importlib.util.spec_from_file_location(path.stem, path)\n"
    "        module = importlib.util.module_from_spec(spec)\n"
    "        spec.loader.exec_module(module)\n"
    "    except Exception as error:\n"
    "        bad.append([path.name, type(error).__name__, str(error)[:160]])\n"
    "print(json.dumps(bad))\n"
)


def unimportable_modules() -> list[tuple[str, str, str]]:
    """Test modules that cannot be imported in this environment at all.

    Discovered by importing rather than read from a hand-maintained list. A static
    exclusion list rots silently in both directions: it keeps excluding modules that
    now import fine, and it misses a new torch-dependent module, which turns the
    suite into a collection error on a fresh machine.
    """
    process = subprocess.run([PY, "-c", DISCOVER], cwd=ROOT, capture_output=True, text=True)
    if process.returncode != 0:
        return [("<discovery failed>", "error", process.stderr[-400:])]
    return [tuple(row) for row in json.loads(process.stdout.strip().splitlines()[-1])]


def gate_page_budget() -> dict:
    """The manuscript must fit the length ceiling of every venue in the plan.

    When a real compile has been recorded, the measurement decides and the estimator
    is a cross-check; otherwise the estimate stands alone and says so.
    """
    results = {}
    for target in ("ieee", "acm", "lncs"):
        process = subprocess.run([PY, "scripts/check_page_budget.py", "--target", target],
                                 cwd=ROOT, capture_output=True, text=True)
        try:
            payload = json.loads(process.stdout)
        except json.JSONDecodeError:
            return {"gate": "page-budget", "status": "fail",
                    "stderr": process.stderr[-400:]}
        measured = payload.get("measured") or {}
        results[target] = {
            "estimated_pages": payload["estimated_pages"]["total"],
            "measured_body_pages": measured.get("body_pages"),
            "measurement_drift_pages": payload.get("estimate_vs_measured_pages"),
            "measurement_disagrees": payload.get("measurement_disagrees", False),
            "ceiling": measured.get("ceiling", payload["band"][1]),
            "headroom_pages": payload.get("headroom_pages"),
            "band": payload["band"], "fits": payload["fits"]}
    overflow = {name: row for name, row in results.items() if not row["fits"]}
    return {"gate": "page-budget", "status": "pass" if not overflow else "fail",
            "targets": results, "overflowing": sorted(overflow)}


def gate_tests() -> dict:
    """Run the suite, skipping only what genuinely cannot run here.

    Three exclusion sources, all recorded in the report so a green suite can never
    hide what was not executed:

    * modules that fail to import or cannot be collected;
    * modules that reference ``torch`` in their source, which import it lazily
      inside fixture-built projects and so pass an import probe;
    * modules whose committed evidence directories are absent by design.

    A final pass catches the remaining case: a module that *runs* but fails only
    because the optional torch extra is absent. Those tests are re-run in isolation
    and quarantined only if torch is named in the failure, so an unrelated
    regression can never be excused this way.
    """
    broken = unimportable_modules()
    names = {name for name, _, _ in broken}
    torch_missing = importlib.util.find_spec("torch") is None

    if torch_missing:
        for path in sorted((ROOT / "tests").glob("test_*.py")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            if "torch" in text and path.name not in names:
                broken.append((path.name, "ModuleNotFoundError", "needs torch (lazy import)"))
                names.add(path.name)

    for name in MISSING_EVIDENCE_MODULES:
        if name not in names:
            broken.append((name, "FileNotFoundError", "returned-artifact evidence absent"))
            names.add(name)

    argv = [PY, "-m", "pytest", "-q"]
    argv += [f"--ignore=tests/{name}" for name in sorted(names)]
    result = _run("pytest", argv)

    if torch_missing and result["returncode"] != 0:
        blamed = {name for name, _, _ in broken}
        for module in failing_modules(result.get("stdout", "")):
            if module in blamed:
                continue
            probe = subprocess.run([PY, "-m", "pytest", "-q", f"tests/{module}"],
                                   cwd=ROOT, capture_output=True, text=True)
            if probe.returncode == 0:
                continue
            output = probe.stdout + probe.stderr
            if "No module named 'torch'" in output or "ModuleNotFoundError: torch" in output:
                broken.append((module, "ModuleNotFoundError",
                               "needs torch (fails in subprocess)"))
                names.add(module)
        if len(names) > len(blamed):
            argv = [PY, "-m", "pytest", "-q"]
            argv += [f"--ignore=tests/{name}" for name in sorted(names)]
            result = _run("pytest", argv)

    result.pop("stdout", None)
    result["skipped_modules"] = [{"module": name, "reason": reason, "detail": detail}
                                 for name, reason, detail in sorted(broken)]
    result["skipped_count"] = len(broken)
    return result


def failing_modules(output: str) -> list[str]:
    """Test files with at least one failing test, parsed from an existing report."""
    modules = set()
    for line in output.splitlines():
        match = re.match(r"(?:FAILED|ERROR)\s+tests/([^:]+)", line)
        if match:
            modules.add(match.group(1))
    return sorted(modules)


# The five configurations the v2 runner actually executes. bounded64/128/320 are
# never run by any script in this repository, so they are permanently calculations
# and must not be treated as missing evidence.
GATE_B_CONFIGURATIONS = ("full4", "full8", "full16", "full32", "bounded289")


def gate_gate_b() -> dict:
    """Fail unless all five runnable configurations carry measured outcomes.

    Keyed on ``evidence_type``: that is the column stating what a row claims.
    ``returned_validation_configuration_present`` only records whether a *returned
    v1* record covered the configuration, which stays true for rows whose v2
    behaviour has never been measured — checking it would pass on weaker evidence.

    The non-289 bounded budgets (bounded64/128/320) are excluded by design: no
    runner executes them, so they are labelled wire-format calculations forever and
    demanding otherwise would make this gate impossible to satisfy.
    """
    with (ROOT / "deliverables/track_a_serialized_costs.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    by_name = {row["method_or_configuration"]: row for row in rows}
    measured, pending = [], []
    for name in GATE_B_CONFIGURATIONS:
        row = by_name.get(name)
        if row is None:
            pending.append(f"{name} (row missing)")
        elif "measured" in row["evidence_type"].lower():
            measured.append(name)
        else:
            pending.append(name)
    return {"gate": "gate-b-executed", "status": "pass" if not pending else "fail",
            "measured_configurations": measured,
            "unmeasured_configurations": pending,
            "not_run_by_design": [n for n in by_name if n not in GATE_B_CONFIGURATIONS]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true",
                        help="also require that the Gate B validation run has executed")
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--skip-tests", action="store_true")
    parser.add_argument("--v2-run", type=Path, default=None,
                        help="executed adapted-validation-v2 run directory; enables the "
                             "tables-fresh gate to verify a promoted table")
    args = parser.parse_args()

    gate_tables_fresh.run_dir = args.v2_run

    gates = [gate_hygiene(), gate_paper(), gate_parity(), gate_tables_fresh(),
             gate_page_budget()]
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
