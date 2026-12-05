"""Versioned validation-only runner adding native Full16/Full32 grid controls.

This creates a NEW protocol and must not overwrite or be described as a replay
of adapted-validation-v1. It uses only the declared validation split. Synthetic
unit fixtures validate plumbing; no medical-image result is implied by tests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import cryptography
from PIL import Image, __version__ as pillow_version
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from src import binary_signed_grid as G, bounded_syndrome as B
from src.paper_aligned_operators import operators, SETTINGS

# (name, module, packet parameter, pixel block, optional verification backend)
CONFIGS = (
    ("full4", G, 4, 4, None),
    ("full8", G, 8, 8, None),
    ("full16", G, 16, 16, None),
    ("full32", G, 32, 32, None),
    ("bounded289", B, 289, 4, "accelerated"),
)
CASES = (
    "intact", "copy32", "local_blur32_surrogate", "jpeg70", "jpeg85",
    "jpeg95", "resize90_restore", "contrast90", "contrast110", "gaussian05",
)
FIXED_COHORT_SHA256 = "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42"
FIXED_SPLIT_COUNTS = {"train": 1500, "validation": 500, "test": 500}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _configs_record():
    return [{"name": name, "parameter": parameter, "block": block,
             "backend": backend or "reference"}
            for name, _, parameter, block, backend in CONFIGS]


def _source_hashes():
    paths = {
        "runner": Path(__file__).resolve(),
        "preparation": ROOT / "scripts/prepare_adapted_validation_v2.py",
        "reviewer": ROOT / "scripts/review_adapted_validation_v2.py",
        "packager": ROOT / "scripts/package_validation_results.py",
        "binary_signed_grid": ROOT / "src/binary_signed_grid.py",
        "bounded_syndrome": ROOT / "src/bounded_syndrome.py",
        "bounded_acceleration": ROOT / "src/bounded_acceleration.py",
        "index_syndrome": ROOT / "src/index_syndrome.py",
        "sparse_refinement": ROOT / "src/sparse_refinement.py",
        "signed_manifest": ROOT / "src/signed_manifest.py",
        "paper_aligned_operators": ROOT / "src/paper_aligned_operators.py",
        "src_package_init": ROOT / "src/__init__.py",
        "paired_coding_analysis": ROOT / "src/paired_coding_analysis.py",
    }
    return {name: _sha256(path) for name, path in paths.items()}


def run(preparation, cohort, out, *, expected_images=500,
        expected_cohort_sha256=FIXED_COHORT_SHA256,
        expected_split_counts=FIXED_SPLIT_COUNTS, authorization=None):
    """Run the frozen v2 matrix on validation RGB only; never open TRAIN/TEST pixels.

    `expected_images` is adjustable only for synthetic tests. The CLI keeps the
    publication run at exactly 500 validation images.
    """
    preparation = Path(preparation)
    cohort = Path(cohort)
    out = Path(out)
    if out.exists():
        raise FileExistsError("new output directory required; refusing overwrite")
    if expected_images < 1:
        raise ValueError("expected_images must be positive")
    if not isinstance(authorization, dict) or authorization.get("source_image_license_reviewed") is not True or authorization.get("validation_run_authorized") is not True:
        raise PermissionError("explicit source-license review and validation-run authorization required")

    cohort_bytes = cohort.read_bytes()
    cohort_digest = hashlib.sha256(cohort_bytes).hexdigest()
    if cohort_digest != expected_cohort_sha256:
        raise ValueError("cohort hash does not match the frozen authorized cohort")
    c = json.loads(cohort_bytes)
    cohort_rows = c.get("selected", [])
    split_counts = {split: sum(row.get("split") == split for row in cohort_rows)
                    for split in ("train", "validation", "test")}
    if len(cohort_rows) != sum(expected_split_counts.values()) or split_counts != expected_split_counts:
        raise ValueError("fixed cohort membership/split counts mismatch")
    p_bytes = (preparation / "preparation.json").read_bytes()
    p = json.loads(p_bytes)
    if p.get("cohort_sha256") != cohort_digest or p.get("ready_for_validation") is not True:
        raise ValueError("fixed validation preparation and matching manifest required")
    prep_auth = p.get("authorization_attestations", {})
    if prep_auth.get("source_image_license_reviewed") is not True or prep_auth.get("validation_preparation_authorized") is not True:
        raise PermissionError("preparation lacks required source/license authorization attestations")
    if (len(p.get("selected", [])) != len(c.get("selected", [])) or
            [{k: r.get(k) for k in e} for r, e in zip(p["selected"], c["selected"])] != c["selected"]):
        raise ValueError("preparation/cohort membership mismatch")

    selected = [r for r in p["selected"] if r.get("split") == "validation"]
    if len(selected) != expected_images:
        raise ValueError(f"expected exactly {expected_images} validation images, got {len(selected)}")
    image_ids = [r["image_id"] for r in selected]
    if len(set(image_ids)) != expected_images:
        raise ValueError("duplicate validation image IDs")

    # Validate the authorized validation inputs before creating any result output.
    # No TRAIN/TEST image path is opened by this runner.
    for row in selected:
        path = preparation / "prepared" / (row["image_id"] + ".png")
        with Image.open(path) as im:
            rgb = np.asarray(im.convert("RGB"))
        if rgb.shape != (512, 512, 3) or hashlib.sha256(rgb.tobytes()).hexdigest() != row.get("prepared_rgb_sha256"):
            raise ValueError("prepared RGB mismatch: " + row["image_id"])

    out.mkdir(parents=True, exist_ok=False)
    (out / "artifacts").mkdir()
    signing_key = Ed25519PrivateKey.generate()
    public_key = signing_key.public_key()
    public_bytes = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    (out / "public-key.bin").write_bytes(public_bytes)
    protocol = {
        "schema": "adapted-validation-v2",
        "cohort_sha256": p["cohort_sha256"],
        "preparation_sha256": hashlib.sha256(p_bytes).hexdigest(),
        "split": "validation",
        "cohort_split_counts": split_counts,
        "images": len(selected),
        "seed_rule": "2301 + fixed validation index",
        "operators": SETTINGS,
        "configs": _configs_record(),
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "numpy": np.__version__,
            "pillow": pillow_version,
            "cryptography": cryptography.__version__,
        },
        "source_sha256": _source_hashes(),
        "public_key_sha256": hashlib.sha256(public_bytes).hexdigest(),
        "public_key_note": "Fingerprint binds this return internally only; it does not authenticate issuer identity.",
        "test_accessed": False,
        "authorization_attestations": {
            "source_image_license_reviewed": True,
            "validation_preparation_authorized": True,
            "validation_run_authorized": True,
        },
        "authorization_note": "Manual CLI attestations are recorded, not independently authenticated by this software.",
        "truth_encoding": "np.packbits row-major 512x512 boolean, bitorder big",
        "limits": [
            "New five-configuration validation protocol; not a replay of adapted-validation-v1.",
            "Full16 and Full32 are grid-resolution controls, not byte-matched controls.",
            "All exact decoded-RGB changes fail integrity, including colloquially benign operations.",
            "No patient independence, semantic lesion-removal, clinical utility, or SOTA claim.",
            "Returned public key is not independent issuer authentication.",
            "Validation is development evidence; this runner opens validation pixels only.",
        ],
    }
    (out / "protocol.json").write_text(json.dumps(protocol, indent=2) + "\n", encoding="utf-8")

    counts = {}
    invariant_violations = 0
    with (out / "rows.jsonl").open("w", buffering=1, encoding="utf-8") as rows, \
            (out / "setup.jsonl").open("w", buffering=1, encoding="utf-8") as setup:
        for index, source in enumerate(selected):
            with Image.open(preparation / "prepared" / (source["image_id"] + ".png")) as im:
                rgb = np.asarray(im.convert("RGB"))
            packets = {}
            maps = {}
            for name, module, parameter, block, backend in CONFIGS:
                kwargs = {"backend": backend} if backend else {}
                began = time.perf_counter()
                packet = module.sign(rgb, signing_key, index, parameter, **kwargs)
                elapsed = time.perf_counter() - began
                packets[name] = packet
                (out / "artifacts" / f"{index:03d}-{name}.bin").write_bytes(packet)
                setup.write(json.dumps({"image_id": source["image_id"], "method": name,
                                        "seconds": elapsed, "bytes": len(packet)}) + "\n")

            for op in operators(rgb, 2301 + index):
                truth = op["pixel_truth"]
                received = op["received"]
                maps[op["case"] + "-truth"] = np.packbits(truth)
                for name, module, parameter, block, backend in CONFIGS:
                    kwargs = {"block": block}
                    if backend:
                        kwargs["backend"] = backend
                    began = time.perf_counter()
                    result = module.verify(received, packets[name], public_key, index, **kwargs)
                    elapsed = time.perf_counter() - began
                    tile_truth = truth.reshape(512 // block, block, 512 // block, block).any(axis=(1, 3))
                    available = result.failed_blocks is not None
                    expected_available = module is G or int(tile_truth.sum()) <= parameter
                    mask = result.failed_blocks.repeat(block, 0).repeat(block, 1) if available else None
                    matches = bool(np.array_equal(result.failed_blocks, tile_truth)) if available else None
                    expected_verdict = "FAILED_INTEGRITY" if truth.any() else "VERIFIED"
                    violation = (result.verdict != expected_verdict or matches is False or
                                 available != expected_available)
                    invariant_violations += int(violation)
                    if available:
                        maps[op["case"] + "-" + name] = result.failed_blocks
                    row = {
                        "image_id": source["image_id"],
                        "lesion_id": source["lesion_id"],
                        "case": op["case"],
                        "family": op["family"],
                        "method": name,
                        "seed": 2301 + index,
                        "parameters": op["parameters"],
                        "rgb_sha256": hashlib.sha256(received.tobytes()).hexdigest(),
                        "changed_pixels": int(truth.sum()),
                        "changed_tiles": int(tile_truth.sum()),
                        "verdict": result.verdict,
                        "reason": result.reason,
                        "fine_map_available": available,
                        "map_matches_tile_truth": matches,
                        "invariant_violation": bool(violation),
                        "seconds": elapsed,
                        "evidence_bytes": len(packets[name]),
                        "missed_pixels": int((truth & ~mask).sum()) if available else None,
                        "extra_pixels": int((mask & ~truth).sum()) if available else None,
                        "pixel_iou": (float((truth & mask).sum() / (truth | mask).sum())
                                      if available and (truth | mask).any() else None),
                    }
                    rows.write(json.dumps(row, allow_nan=False) + "\n")
                    key = name + "/" + op["case"]
                    counts[key] = counts.get(key, 0) + 1
            np.savez_compressed(out / "artifacts" / f"{index:03d}-maps.npz", **maps)
            print(f"Validation {index + 1}/{len(selected)}", flush=True)

    summary = {
        "schema": "adapted-validation-v2-summary",
        "completed": True,
        "images": len(selected),
        "methods": len(CONFIGS),
        "rows": sum(counts.values()),
        "counts": counts,
        "invariant_violations": invariant_violations,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preparation", required=True, type=Path)
    parser.add_argument("--cohort", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--source-image-license-reviewed", action="store_true", required=True,
                        help="attest that source-image terms permit this local validation run")
    parser.add_argument("--authorize-validation-only-run", action="store_true", required=True,
                        help="attest that the validation-only run is authorized; no test access")
    args = parser.parse_args()
    result = run(args.preparation, args.cohort, args.out, expected_images=500, authorization={
        "source_image_license_reviewed": args.source_image_license_reviewed,
        "validation_run_authorized": args.authorize_validation_only_run,
    })
    print(json.dumps(result, indent=2))
    if result["invariant_violations"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
