#!/usr/bin/env python3
"""One-touch, fail-closed launcher for the adapted-validation-v2 Track A matrix.

This wrapper exists so that a fresh environment (local machine or Kaggle session)
can produce the five-configuration validation result with a single command, while
keeping every safeguard of ``scripts/experiment_adapted_validation_v2.py``:

* the frozen cohort SHA-256 must match ``c524a43f...``;
* ``test_accessed`` stays ``False`` and TRAIN/TEST pixels are never opened;
* both authorization attestations must be passed explicitly on the command line;
* an existing output directory is never overwritten.

It also packages the returned public key with its out-of-band SHA-256
fingerprint, and records which locator backend actually served the run, so a
reviewer can tell a pure-Python run from a compiled one.

Exit codes: 0 success, 2 invariant violations, 3 preconditions unmet.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy
import cryptography
from PIL import __version__ as pillow_version

from src import bounded_acceleration

FIXED_COHORT_SHA256 = "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42"
EXPECTED_IMAGES = 500
EXPECTED_ROWS = EXPECTED_IMAGES * 10 * 5


def _imports():
    import importlib.util

    def load(name, relative):
        spec = importlib.util.spec_from_file_location(name, ROOT / relative)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return (load("adapted_validation_v2_preparer", "scripts/prepare_adapted_validation_v2.py"),
            load("adapted_validation_v2_runner", "scripts/experiment_adapted_validation_v2.py"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True,
                        help="frozen adapted cohort JSON (SHA-256 must equal the pinned digest)")
    parser.add_argument("--images", type=Path, required=True,
                        help="directory holding the ISIC 2019 image files (validation IDs only are opened)")
    parser.add_argument("--preparation", type=Path, default=None,
                        help="reuse an existing preparation directory; omit to rebuild it")
    parser.add_argument("--out", type=Path, required=True,
                        help="fresh output directory for the preparation and the run")
    parser.add_argument("--reuse-prepared", action="store_true",
                        help="reuse the existing --preparation directory instead of rebuilding it")
    parser.add_argument("--source-image-license-reviewed", action="store_true", required=True,
                        help="attest that the source-image terms permit this local validation run")
    parser.add_argument("--authorize-validation-only-run", action="store_true", required=True,
                        help="attest that a validation-only run is authorized; no test access")
    return parser


def _environment() -> dict:
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "numpy": numpy.__version__,
        "pillow": pillow_version,
        "cryptography": cryptography.__version__,
        "locator_backend": bounded_acceleration.native_backend(),
    }


def run(args) -> dict:
    preparer, runner = _imports()
    if args.out.exists():
        raise FileExistsError("new output directory required; refusing to overwrite")
    if not args.manifest.is_file():
        raise FileNotFoundError("cohort manifest not found")
    digest = hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    if digest != FIXED_COHORT_SHA256:
        raise ValueError(f"cohort SHA-256 {digest} does not match the frozen authorized cohort")

    args.out.mkdir(parents=True, exist_ok=False)
    preparation = args.preparation
    if preparation is None or not args.reuse_prepared:
        preparation = args.out / "preparation"
        preparer.prepare(
            args.manifest, args.images, preparation,
            expected_cohort_sha256=FIXED_COHORT_SHA256,
            authorization={"source_image_license_reviewed": True,
                           "validation_preparation_authorized": True},
        )

    result = runner.run(
        preparation, args.manifest, args.out / "run",
        expected_images=EXPECTED_IMAGES,
        expected_cohort_sha256=FIXED_COHORT_SHA256,
        authorization={"source_image_license_reviewed": True,
                       "validation_run_authorized": True},
    )

    run_dir = args.out / "run"
    fingerprint = {
        "file": "public-key.bin",
        "sha256": hashlib.sha256((run_dir / "public-key.bin").read_bytes()).hexdigest(),
        "note": ("Record this digest out of band before publishing. The digest binds this "
                 "return internally; it does not authenticate the issuer identity."),
    }
    (run_dir / "public-key.sha256").write_text(
        fingerprint["sha256"] + "  public-key.bin\n", encoding="utf-8")
    environment = _environment()
    (run_dir / "environment.json").write_text(json.dumps(environment, indent=2) + "\n",
                                              encoding="utf-8")
    attestation = {
        "schema": "adapted-validation-v2-attestation",
        "cohort_sha256": FIXED_COHORT_SHA256,
        "test_accessed": False,
        "expected_images": EXPECTED_IMAGES,
        "expected_rows": EXPECTED_ROWS,
        "observed_rows": result["rows"],
        "invariant_violations": result["invariant_violations"],
        "locator_backend": environment["locator_backend"],
        "environment": environment,
        "public_key": fingerprint,
        "authorization_attestations": {
            "source_image_license_reviewed": True,
            "validation_run_authorized": True,
        },
        "limits": [
            "Validation/development evidence only; no TEST or PH2 pixels were opened.",
            "The public-key fingerprint binds this return internally; it does not authenticate issuer identity.",
            "Wall-clock timings record system run time; they are not cryptographic attestations.",
            "Image-level descriptive summaries only; no patient-level inference is possible here.",
        ],
    }
    (run_dir / "attestation.json").write_text(json.dumps(attestation, indent=2) + "\n",
                                              encoding="utf-8")
    return attestation


def main() -> int:
    args = build_parser().parse_args()
    try:
        attestation = run(args)
    except (FileExistsError, FileNotFoundError, PermissionError, ValueError) as error:
        print(json.dumps({"status": "preconditions_unmet", "error": str(error)}, indent=2))
        return 3
    print(json.dumps(attestation, indent=2))
    return 2 if attestation["invariant_violations"] else 0


if __name__ == "__main__":
    sys.exit(main())
