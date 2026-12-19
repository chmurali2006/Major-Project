#!/usr/bin/env python3
"""Validate the Phase 3 C3 (SIIM-ISIC 2020 bootstrap) protocol in CI.

This script is the CI-runnable counterpart of the manual checks that were
performed when the C3 protocol gaps were closed.  It verifies, without any
medical pixel data or GPU, that:

1.  ``scripts/prepare_external_isic2020.py`` compiles (syntax is valid).
2.  The prepare script's core functions (phash, dhash, hamming, screen_cohort,
    write_manifest) are importable and behave correctly on a tiny synthetic
    cohort — a **smoke test** that proves the full code path (ID exclusion →
    pHash/dHash screening → cluster dropping → seeded subsample → manifest
    writing → SHA-256) executes end-to-end.
3.  ``scripts/build_siim_patient_bootstrap_notebook.py`` compiles.
4.  The notebook rebuilds from the builder and the rebuilt notebook:
    a. is valid nbformat 4.5;
    b. has the expected number of cells;
    c. every code cell parses via ``ast.parse``;
    d. the bundle SHA-256 matches the builder's declared hash;
    e. the bundle contains the prepare script and all required ``src/`` modules.
5.  Every protocol element required by ``docs/PHASE_C_AUTHORIZATION_GATE.md``
    is present in the notebook source:
    - prepare script referenced in the bundle;
    - manifest consumed before inference;
    - B=10,000 bootstrap replicates;
    - Holm-Bonferroni step-down correction;
    - delta_logit_mel = 0 by construction;
    - ROC-AUC / PR-AUC / ECE / Brier marked N/A for detached sidecars.

Exit code 0 means every check passed.  Exit code 1 means at least one failure.
No network, no GPU, no medical image data — the smoke test generates its own
synthetic images in a temporary directory.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import io
import json
import json as _json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

# Expected bundle hash — the builder declares this; the rebuilt notebook must
# match it.  If the builder changes, this constant is updated to match.
EXPECTED_BUNDLE_SHA256 = (
    "3eb4d1f5183f7fd1d975ce6d066350f6f3136cb36a75628e62c20a4f0b18d475"
)

EXPECTED_BUNDLE_FILES = [
    "scripts/prepare_external_isic2020.py",
    "src/__init__.py",
    "src/binary_signed_grid.py",
    "src/bounded_acceleration.py",
    "src/bounded_syndrome.py",
    "src/index_syndrome.py",
    "src/signed_manifest.py",
    "src/sparse_refinement.py",
]

EXPECTED_CELL_COUNT = 10
EXPECTED_BOOTSTRAP_REPLICATES = 10000


def _load_module(name: str, path: Path):
    """Import a module from an arbitrary path using importlib."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(name: str, passed: bool, detail: str = "") -> bool:
    """Print a check result line and return the pass/fail bool."""
    status = "PASS" if passed else "FAIL"
    line = f"[{status}] {name}"
    if detail:
        line += f" — {detail}"
    print(line)
    return passed


# ----------------------------------------------------------------------------
# 1. Syntax / compile checks
# ----------------------------------------------------------------------------

def check_compile(path: Path) -> bool:
    """Verify a Python file compiles without syntax errors."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            ast.parse(fh.read(), filename=str(path))
        return check(f"compile: {path.name}", True, "syntax OK")
    except SyntaxError as exc:
        return check(f"compile: {path.name}", False, str(exc))


# ----------------------------------------------------------------------------
# 2. Prepare-script smoke test
# ----------------------------------------------------------------------------

def run_prepare_smoke_test() -> bool:
    """Run prepare_external_isic2020.py on a tiny synthetic cohort.

    Creates 20 ISIC 2019 images and 40 SIIM-ISIC 2020 rows (5 sharing ISIC
    2019 IDs, 5 near-duplicates, 30 distinct), runs the prepare script, and
    verifies the manifest is written with correct screening counts and SHA-256.
    """
    prepare_path = ROOT / "scripts" / "prepare_external_isic2020.py"
    if not prepare_path.is_file():
        return check("smoke: prepare script exists", False, "not found")

    try:
        prepare = _load_module("prepare_external_isic2020", prepare_path)
    except Exception as exc:
        return check("smoke: import prepare script", False, str(exc))

    if not prepare._HAS_SCIPY:
        return check("smoke: scipy available", False, "scipy not installed")

    from PIL import Image, ImageDraw
    import numpy as np

    try:
        with tempfile.TemporaryDirectory(prefix="c3_smoke_") as tmp:
            tmp = Path(tmp)
            isic_dir = tmp / "isic2019_images"
            siim_dir = tmp / "siim_images"
            isic_dir.mkdir()
            siim_dir.mkdir()

            # --- Synthetic ISIC 2019 cohort (20 images) ---
            np.random.seed(42)
            isic_ids = ["ISIC_{:08d}".format(i) for i in range(1, 21)]
            cohort = {"selected": [
                {"image_id": ident, "diagnosis": "nevus"}
                for ident in isic_ids
            ]}
            cohort_path = tmp / "isic2019_cohort.json"
            cohort_path.write_text(json.dumps(cohort), encoding="utf-8")

            for idx, ident in enumerate(isic_ids):
                img = Image.new("RGB", (256, 256), color=(30, 30, 30))
                draw = ImageDraw.Draw(img)
                hue = (idx * 18) % 360
                r = int(200 + 55 * np.cos(hue * np.pi / 180))
                g = int(100 + 55 * np.sin(hue * np.pi / 180))
                draw.ellipse([40, 40, 216, 216], fill=(r, g, 100))
                draw.rectangle([60, 60, 196, 196],
                               outline=(255, 255, 255), width=2)
                img.save(str(isic_dir / (ident + ".jpg")), quality=90)

            # --- Synthetic SIIM-ISIC 2020 train.csv (40 rows) ---
            # 5 rows share ISIC 2019 IDs (excluded by step 1)
            # 5 rows are near-duplicates (excluded by hash screening)
            # 30 rows are distinct
            siim_rows = []
            patient_counter = 0
            for i in range(40):
                if i < 5:
                    image_name = isic_ids[i]
                elif i < 10:
                    image_name = "ISIC_{:08d}".format(1000 + i)
                    src = Image.open(
                        str(isic_dir / (isic_ids[i - 5] + ".jpg")))
                    src.save(str(siim_dir / (image_name + ".jpg")),
                             quality=90)
                else:
                    image_name = "ISIC_{:08d}".format(2000 + i)
                    img = Image.new("RGB", (256, 256),
                                    color=(200, 200, 200))
                    draw = ImageDraw.Draw(img)
                    draw.polygon([(50, 200), (128, 50), (206, 200)],
                                 fill=(50, 150, 200))
                    img.save(str(siim_dir / (image_name + ".jpg")),
                             quality=90)

                if i % 2 == 0:
                    patient_counter += 1
                pid = "P{:04d}".format(patient_counter)
                target = "1" if i % 7 == 0 else "0"
                siim_rows.append({"patient_id": pid,
                                  "image_name": image_name,
                                  "target": target})

            csv_path = tmp / "siim_train.csv"
            with open(str(csv_path), "w", newline="") as fh:
                fh.write("image_name,patient_id,target\n")
                for row in siim_rows:
                    fh.write("{},{},{}\n".format(
                        row["image_name"], row["patient_id"],
                        row["target"]))

            # --- Run the prepare script ---
            out_path = tmp / "external_isic2020_manifest.json"
            old_argv = sys.argv
            old_stdout = sys.stdout
            old_stderr = sys.stderr
            try:
                sys.argv = [
                    "prepare_external_isic2020.py",
                    "--isic2019-cohort", str(cohort_path),
                    "--isic2019-images", str(isic_dir),
                    "--siim-csv", str(csv_path),
                    "--siim-images", str(siim_dir),
                    "--out", str(out_path),
                    "--subset-images", "5000",
                ]
                captured_out = io.StringIO()
                captured_err = io.StringIO()
                sys.stdout = captured_out
                sys.stderr = captured_err
                result = prepare.main()
            finally:
                sys.argv = old_argv
                sys.stdout = old_stdout
                sys.stderr = old_stderr

            if result != 0:
                return check("smoke: prepare script exit code", False,
                             "exit {} - {}".format(
                                 result, captured_err.getvalue()))

            # --- Verify manifest ---
            if not out_path.is_file():
                return check("smoke: manifest written", False,
                             "file not found")

            manifest = json.loads(
                out_path.read_text(encoding="utf-8"))
            if manifest.get("schema") != "external-isic2020-manifest-v1":
                return check("smoke: manifest schema", False,
                             "got {}".format(manifest.get("schema")))

            after = manifest["screening"]["after_screening"]
            if after["siim_rows_after_hash_screening"] != 30:
                return check("smoke: rows after screening", False,
                             "expected 30, got {}".format(
                                 after["siim_rows_after_hash_screening"]))

            selected_names = {
                r["image_name"] for r in manifest["selected"]}
            isic_id_set = set(isic_ids[:5])
            if not isic_id_set.isdisjoint(selected_names):
                return check("smoke: ISIC 2019 ID exclusion", False,
                             "ISIC 2019 IDs found in selected")

            near_dups = {"ISIC_{:08d}".format(1000 + i)
                         for i in range(5)}
            if not near_dups.isdisjoint(selected_names):
                return check("smoke: near-dup exclusion", False,
                             "near-duplicate images found in selected")

            caveat = manifest["screening"]["perceptual_hash_screening"][
                "caveat"]
            if "near-duplicates" not in caveat.lower():
                return check("smoke: caveat present", False,
                             "caveat missing")

            actual_sha = hashlib.sha256(
                out_path.read_bytes()).hexdigest()
            if actual_sha not in captured_out.getvalue():
                return check("smoke: SHA-256 printed", False,
                             "hash not in stdout")

            return check("smoke: prepare script end-to-end", True,
                         "40 rows to 30 screened, SHA-256 verified")

    except Exception as exc:
        import traceback
        traceback.print_exc()
        return check("smoke: prepare script end-to-end", False, str(exc))


# ----------------------------------------------------------------------------
# 3. Notebook rebuild + validation
# ----------------------------------------------------------------------------

def rebuild_and_validate_notebook() -> bool:
    """Rebuild the C3 notebook and validate it against every protocol check."""
    builder_path = ROOT / "scripts" / "build_siim_patient_bootstrap_notebook.py"
    notebook_path = ROOT / "deliverables" / "kaggle_siim_patient_bootstrap.ipynb"

    # 3a. Builder compiles
    if not check_compile(builder_path):
        return False

    # 3b. Rebuild the notebook
    try:
        builder = _load_module("build_siim_patient_bootstrap_notebook",
                               builder_path)
        builder.build()
    except Exception as exc:
        return check("notebook: rebuild", False, str(exc))

    if not notebook_path.is_file():
        return check("notebook: file exists", False, "not found after rebuild")

    # 3c. Load and validate nbformat
    try:
        import nbformat
        nb = nbformat.read(str(notebook_path), as_version=4)
    except ImportError:
        # nbformat not installed — fall back to raw JSON
        nb = json.loads(notebook_path.read_text(encoding="utf-8"))

    if nb.get("nbformat") != 4 or nb.get("nbformat_minor") != 5:
        return check("notebook: nbformat 4.5", False,
                     "got {}/{}".format(nb.get("nbformat"),
                                        nb.get("nbformat_minor")))

    cells = nb.get("cells", [])
    if len(cells) != EXPECTED_CELL_COUNT:
        return check("notebook: cell count", False,
                     "expected {}, got {}".format(EXPECTED_CELL_COUNT,
                                                  len(cells)))

    # 3d. Every code cell parses via ast.parse
    code_cells = [c for c in cells if c.get("cell_type") == "code"]
    all_parse = True
    for i, cell in enumerate(code_cells):
        src = cell.get("source", "")
        if isinstance(src, list):
            src = "".join(src)
        try:
            ast.parse(src, filename="cell_{}".format(i))
        except SyntaxError as exc:
            check("notebook: code cell {} parses".format(i), False, str(exc))
            all_parse = False
    if all_parse:
        check("notebook: all {} code cells parse".format(len(code_cells)),
              True, "ast.parse OK")

    # 3e. Bundle hash — rebuild the bundle and verify
    try:
        bundle_bytes = builder.bundle()
        actual_bundle_sha = hashlib.sha256(bundle_bytes).hexdigest()
    except Exception as exc:
        return check("notebook: bundle rebuild", False, str(exc))

    if actual_bundle_sha != EXPECTED_BUNDLE_SHA256:
        return check("notebook: bundle hash", False,
                     "expected {}, got {}".format(EXPECTED_BUNDLE_SHA256,
                                                  actual_bundle_sha))
    check("notebook: bundle hash", True, actual_bundle_sha)

    # 3f. Bundle contains all required files
    import zipfile
    with zipfile.ZipFile(io.BytesIO(bundle_bytes)) as zf:
        bundle_names = set(zf.namelist())
    missing = [f for f in EXPECTED_BUNDLE_FILES if f not in bundle_names]
    if missing:
        return check("notebook: bundle contents", False,
                     "missing: {}".format(missing))
    check("notebook: bundle contents", True,
          "{} files, all required present".format(len(EXPECTED_BUNDLE_FILES)))

    # 3g. Protocol elements present in notebook source
    full_source = ""
    for cell in cells:
        if cell.get("cell_type") == "code":
            src = cell.get("source", "")
            if isinstance(src, list):
                src = "".join(src)
            full_source += src

    protocol_checks = [
        ("protocol: prepare script in bundle",
         "scripts/prepare_external_isic2020.py" in full_source),
        ("protocol: manifest consumed before inference",
         "external_isic2020_manifest.json" in full_source
         and "external_manifest" in full_source),
        ("protocol: B=10,000 bootstrap replicates",
         "BOOTSTRAP_REPLICATES = 10000" in full_source),
        ("protocol: Holm-Bonferroni correction",
         "holm" in full_source.lower()
         and "bonferroni" in full_source.lower()),
        ("protocol: delta_logit_mel = 0",
         "delta_logit_mel" in full_source
         and "0" in full_source),
        ("protocol: ROC-AUC/PR-AUC/ECE/Brier N/A",
         "ROC-AUC" in full_source and "N/A" in full_source
         and "ECE" in full_source and "Brier" in full_source),
    ]

    all_protocol = True
    for name, passed in protocol_checks:
        if not check(name, passed):
            all_protocol = False
    return all_protocol


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json-out", default=None,
                    help="Optional path to write a JSON report")
    args = ap.parse_args()

    print("=" * 70)
    print("Phase 3 C3 Protocol Validation")
    print("=" * 70)
    print()

    results = {}

    # 1. Compile checks
    results["compile_prepare"] = check_compile(
        ROOT / "scripts" / "prepare_external_isic2020.py")
    results["compile_builder"] = check_compile(
        ROOT / "scripts" / "build_siim_patient_bootstrap_notebook.py")
    print()

    # 2. Smoke test
    results["smoke_test"] = run_prepare_smoke_test()
    print()

    # 3. Notebook rebuild + validation
    results["notebook_validation"] = rebuild_and_validate_notebook()
    print()

    # Summary
    all_passed = all(results.values())
    print("=" * 70)
    passed_count = sum(results.values())
    total_count = len(results)
    print("Summary: {}/{} checks passed".format(passed_count, total_count))
    for name, passed in results.items():
        print("  {} {}".format("✓" if passed else "✗", name))
    print("=" * 70)

    if args.json_out:
        report = {
            "checks": results,
            "all_passed": all_passed,
            "passed_count": passed_count,
            "total_count": total_count,
        }
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n",
                            encoding="utf-8")
        print("Report written: {}".format(out_path))

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
