"""Audit the version-2 five-method validation return without loading pixels/code."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from contextlib import ExitStack
import hashlib
import io
import json
from pathlib import Path
import zipfile
import sys

import numpy as np
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import binary_signed_grid as G, bounded_syndrome as B
from src.paper_aligned_operators import SETTINGS
from scripts.experiment_adapted_validation_v2 import (
    CASES, CONFIGS, FIXED_COHORT_SHA256, FIXED_SPLIT_COUNTS,
)
from src.paired_coding_analysis import paired_interval, wilson

METHODS = {
    "full4": (G, 4, 4, 524378),
    "full8": (G, 8, 8, 131162),
    "full16": (G, 16, 16, 32858),
    "full32": (G, 32, 32, 8282),
    "bounded289": (B, 4, 289, 18620),
}
SOURCE_PATHS = {
    "runner": "scripts/experiment_adapted_validation_v2.py",
    "preparation": "scripts/prepare_adapted_validation_v2.py",
    "reviewer": "scripts/review_adapted_validation_v2.py",
    "packager": "scripts/package_validation_results.py",
    "binary_signed_grid": "src/binary_signed_grid.py",
    "bounded_syndrome": "src/bounded_syndrome.py",
    "bounded_acceleration": "src/bounded_acceleration.py",
    "index_syndrome": "src/index_syndrome.py",
    "sparse_refinement": "src/sparse_refinement.py",
    "signed_manifest": "src/signed_manifest.py",
    "paper_aligned_operators": "src/paper_aligned_operators.py",
    "src_package_init": "src/__init__.py",
    "paired_coding_analysis": "src/paired_coding_analysis.py",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _derive_analysis(ids, index, setup_index, *, repetitions=10000, seed=5101):
    require(type(repetitions) is int and repetitions >= 100,
            "at least 100 paired bootstrap repetitions required")
    draws = np.random.default_rng(seed).integers(0, len(ids), size=(repetitions, len(ids)))
    groups = []
    paired = []
    for case in CASES:
        for method, (_, block, _, size) in METHODS.items():
            rows = [index[(image_id, case, method)] for image_id in ids]
            available = [row for row in rows if row["fine_map_available"]]
            successes = len(available)
            ious = [row["pixel_iou"] for row in available if row["pixel_iou"] is not None]
            groups.append({
                "case": case,
                "method": method,
                "n_images": len(ids),
                "fine_maps": successes,
                "coverage": successes / len(ids),
                "coverage_wilson95_descriptive": wilson(successes, len(ids)),
                "evidence_bytes": size,
                "grid_block_pixels": block,
                "mean_verify_seconds_all": float(np.mean([row["seconds"] for row in rows])),
                "median_verify_seconds_all": float(np.median([row["seconds"] for row in rows])),
                "mean_pixel_iou_available_only": float(np.mean(ious)) if ious else None,
                "missed_pixels_available_only": sum(row["missed_pixels"] for row in available) if available else None,
                "extra_pixels_available_only": sum(row["extra_pixels"] for row in available) if available else None,
            })
        bounded = [index[(image_id, case, "bounded289")] for image_id in ids]
        for comparator in ("full4", "full8", "full16", "full32"):
            full = [index[(image_id, case, comparator)] for image_id in ids]
            full_size = METHODS[comparator][3]
            bounded_size = METHODS["bounded289"][3]
            paired.append({
                "case": case,
                "method": "bounded289",
                "minus": comparator,
                "n_paired_images": len(ids),
                "coverage_difference": paired_interval(
                    [row["fine_map_available"] for row in bounded],
                    [row["fine_map_available"] for row in full], draws),
                "verify_seconds_difference_all": paired_interval(
                    [row["seconds"] for row in bounded],
                    [row["seconds"] for row in full], draws),
                "bounded_evidence_bytes": bounded_size,
                "comparator_evidence_bytes": full_size,
                "bounded_bytes_reduction_percent": 100.0 * (full_size - bounded_size) / full_size,
                "timing_warning": "Includes abstentions; not time to a successful fine map.",
            })

    setup_summary = []
    for method, (_, _, _, size) in METHODS.items():
        rows = [setup_index[(image_id, method)] for image_id in ids]
        setup_summary.append({
            "method": method,
            "evidence_bytes": size,
            "mean_sign_seconds": float(np.mean([row["seconds"] for row in rows])),
            "median_sign_seconds": float(np.median([row["seconds"] for row in rows])),
        })

    return {
        "schema": "adapted-validation-v2-descriptive-analysis",
        "resampling_unit": "paired source image NOT patient",
        "bootstrap_repetitions": repetitions,
        "bootstrap_seed": seed,
        "groups": groups,
        "paired_comparisons": paired,
        "setup": setup_summary,
        "limits": [
            "Validation/development evidence only; intervals are descriptive, not confirmatory.",
            "Bootstrap unit is source image, not patient; patient independence is unverified.",
            "Wilson intervals are descriptive and do not correct clustering or selection.",
            "Available-only IoU excludes abstentions; always read alongside map coverage.",
            "Timing is one run per image/method/case without repeated-run or machine-independent guarantees.",
            "Bootstrap comparisons are not multiplicity-adjusted and do not support SOTA claims.",
            "No independent pixel replay, clinical utility, or issuer authentication is established.",
        ],
    }


def _write_csv(path, rows):
    require(bool(rows), "cannot write empty analysis table")
    with Path(path).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _read_analysis_inputs(paths):
    members = {}
    archives = []
    stack = ExitStack()
    for path in map(Path, paths):
        archive = stack.enter_context(zipfile.ZipFile(path))
        require(archive.testzip() is None, "corrupt archive")
        archives.append({"name": path.name, "bytes": path.stat().st_size,
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        for name in archive.namelist():
            require(name not in members, "duplicate archive member")
            members[name] = archive
    return stack, members, archives


def review(paths, cohort_path, out, *, expected_images=500,
           expected_cohort_sha256=FIXED_COHORT_SHA256,
           expected_split_counts=FIXED_SPLIT_COUNTS,
           bootstrap_repetitions=10000, bootstrap_seed=5101):
    """Validate return structure, signatures, exact maps and paired row arithmetic.

    This is a receipt audit, not an independent transformation/model replay. The
    expected_images override exists for synthetic unit fixtures; the CLI is fixed
    at 500 validation images.
    """
    out = Path(out)
    require(not out.exists(), "new audit output directory required")
    require(expected_images >= 1, "expected_images must be positive")
    stack, members, archives = _read_analysis_inputs(paths)
    try:
        def read(name):
            require(name in members, "missing member: " + name)
            return members[name].read(name)

        cohort_bytes = Path(cohort_path).read_bytes()
        cohort = json.loads(cohort_bytes)
        require(read("cohort.json") == cohort_bytes, "fixed cohort differs")
        preparation_bytes = read("preparation.json")
        preparation = json.loads(preparation_bytes)
        protocol = json.loads(read("protocol.json"))
        summary = json.loads(read("summary.json"))
        require(protocol.get("schema") == "adapted-validation-v2", "wrong protocol schema")
        require(protocol.get("split") == "validation" and protocol.get("test_accessed") is False,
                "protocol split/status mismatch")
        require(protocol.get("operators") == SETTINGS, "operator protocol mismatch")
        require(protocol.get("configs") == [
            {"name": name, "parameter": parameter, "block": block,
             "backend": backend or "reference"}
            for name, _, parameter, block, backend in CONFIGS
        ], "method configuration differs")
        cohort_digest = hashlib.sha256(cohort_bytes).hexdigest()
        require(cohort_digest == expected_cohort_sha256, "cohort is not the frozen authorized cohort")
        cohort_rows = cohort.get("selected", [])
        split_counts = {split: sum(row.get("split") == split for row in cohort_rows)
                        for split in ("train", "validation", "test")}
        require(len(cohort_rows) == sum(expected_split_counts.values()) and
                split_counts == expected_split_counts,
                "frozen cohort membership/split counts mismatch")
        require(protocol.get("cohort_sha256") == preparation.get("cohort_sha256") == cohort_digest,
                "cohort hash mismatch")
        require(protocol.get("cohort_split_counts") == split_counts, "protocol split counts mismatch")
        require(protocol.get("preparation_sha256") == hashlib.sha256(preparation_bytes).hexdigest(),
                "preparation hash mismatch")
        require(preparation.get("ready_for_validation") is True and
                preparation.get("prepared_split") == "validation",
                "preparation is not marked validation-ready")
        prep_auth = preparation.get("authorization_attestations", {})
        protocol_auth = protocol.get("authorization_attestations", {})
        require(prep_auth.get("source_image_license_reviewed") is True and
                prep_auth.get("validation_preparation_authorized") is True and
                protocol_auth.get("source_image_license_reviewed") is True and
                protocol_auth.get("validation_preparation_authorized") is True and
                protocol_auth.get("validation_run_authorized") is True,
                "authorization attestations missing")
        require("Manual CLI attestations" in protocol.get("authorization_note", ""),
                "authorization provenance note missing")
        selected_all = preparation.get("selected", [])
        cohort_selected = cohort.get("selected", [])
        require(len(selected_all) == len(cohort_selected) and
                all(all(row.get(k) == v for k, v in expected.items())
                    for row, expected in zip(selected_all, cohort_selected)),
                "preparation/cohort identity mismatch")
        selected = [row for row in selected_all if row.get("split") == "validation"]
        ids = [row.get("image_id") for row in selected]
        require(len(ids) == expected_images and len(set(ids)) == expected_images,
                "validation membership count/uniqueness mismatch")
        require(protocol.get("images") == expected_images, "protocol image count mismatch")
        cohort_ids = {row.get("image_id") for row in selected_all}
        validation_ids = set(ids)
        test_ids = {row.get("image_id") for row in selected_all if row.get("split") == "test"}
        require(not validation_ids & test_ids, "validation/test membership overlap")
        require(validation_ids <= cohort_ids, "validation ID missing from cohort")

        # Verify source files are present in the archive and exactly match both
        # the local run source and the protocol's recorded digest.
        expected_archive_names = {"code/" + path for path in SOURCE_PATHS.values()}
        actual_code_names = {name for name in members if name.startswith("code/")}
        require(actual_code_names == expected_archive_names, "unexpected/missing bundled source files")
        for name, relative in SOURCE_PATHS.items():
            local_bytes = (ROOT / relative).read_bytes()
            archived_bytes = read("code/" + relative)
            require(local_bytes == archived_bytes, "returned source differs: " + relative)
            require(protocol.get("source_sha256", {}).get(name) == hashlib.sha256(local_bytes).hexdigest(),
                    "source hash mismatch: " + relative)

        rows = [json.loads(line) for line in read("rows.jsonl").splitlines() if line.strip()]
        setup = [json.loads(line) for line in read("setup.jsonl").splitlines() if line.strip()]
        index = {(row.get("image_id"), row.get("case"), row.get("method")): row for row in rows}
        expected_keys = {(image_id, case, method) for image_id in ids for case in CASES for method in METHODS}
        require(len(index) == len(rows) == len(expected_keys), "row cardinality/duplicate mismatch")
        require(set(index) == expected_keys, "paired image/case/method matrix mismatch")
        setup_index = {(row.get("image_id"), row.get("method")): row for row in setup}
        expected_setup = {(image_id, method) for image_id in ids for method in METHODS}
        require(len(setup_index) == len(setup) == len(expected_setup) and set(setup_index) == expected_setup,
                "setup matrix mismatch")
        counts = dict(Counter(row["method"] + "/" + row["case"] for row in rows))
        require(summary == {
            "schema": "adapted-validation-v2-summary",
            "completed": True,
            "images": expected_images,
            "methods": len(METHODS),
            "rows": len(expected_keys),
            "counts": counts,
            "invariant_violations": 0,
        }, "summary mismatch or invariant failure")

        public_bytes = read("public-key.bin")
        require(len(public_bytes) == 32, "invalid Ed25519 public key length")
        require(protocol.get("public_key_sha256") == hashlib.sha256(public_bytes).hexdigest(),
                "public-key fingerprint mismatch")
        public_key = Ed25519PublicKey.from_public_bytes(public_bytes)
        signature_count = 0
        map_count = 0
        expected_artifacts = set()

        for index_number, source in enumerate(selected):
            image_id = source["image_id"]
            for method, (module, block, parameter, size) in METHODS.items():
                artifact = f"artifacts/{index_number:03d}-{method}.bin"
                expected_artifacts.add(artifact)
                packet = read(artifact)
                require(len(packet) == size, "packet size mismatch: " + method)
                public_key.verify(packet[-64:], module.DOMAIN + packet[:-64])
                signature_count += 1
                header = module.HEADER.unpack(packet[:module.HEADER.size])
                expected_header = ((module.MAGIC, index_number, 512, 512, block, parameter)
                                   if module is B else
                                   (module.MAGIC, 1, index_number, 512, 512, block))
                require(header == expected_header, "packet context mismatch: " + method)
                setup_row = setup_index[(image_id, method)]
                require(setup_row.get("bytes") == size and
                        np.isfinite(setup_row.get("seconds")) and setup_row["seconds"] >= 0,
                        "invalid setup measurement: " + method)

            maps_name = f"artifacts/{index_number:03d}-maps.npz"
            expected_artifacts.add(maps_name)
            with np.load(io.BytesIO(read(maps_name)), allow_pickle=False) as arrays:
                expected_array_names = {case + "-truth" for case in CASES}
                common_parameters = []
                for case in CASES:
                    received_hashes = set()
                    packed = arrays[case + "-truth"]
                    require(packed.dtype == np.uint8 and packed.shape == (32768,), "truth mask encoding mismatch")
                    truth = np.unpackbits(packed).reshape(512, 512).astype(bool)
                    for method, (module, block, parameter, size) in METHODS.items():
                        row = index[(image_id, case, method)]
                        received_hashes.add(row.get("rgb_sha256"))
                        common_parameters.append(row.get("parameters"))
                        tile_truth = truth.reshape(512 // block, block, 512 // block, block).any(axis=(1, 3))
                        require(row.get("seed") == 2301 + index_number and
                                row.get("lesion_id") == source.get("lesion_id"), "row identity/seed mismatch")
                        require(row.get("changed_pixels") == int(truth.sum()) and
                                row.get("changed_tiles") == int(tile_truth.sum()), "changed-count mismatch")
                        require(row.get("evidence_bytes") == size and
                                np.isfinite(row.get("seconds")) and row["seconds"] >= 0,
                                "invalid row byte/time value")
                        expected_verdict = "FAILED_INTEGRITY" if truth.any() else "VERIFIED"
                        require(row.get("verdict") == expected_verdict and
                                row.get("invariant_violation") is False, "integrity verdict/invariant mismatch")
                        available = row.get("fine_map_available")
                        require(type(available) is bool, "map availability must be boolean")
                        expected_available = module is G or int(tile_truth.sum()) <= parameter
                        require(available is expected_available, "map availability violates method capacity")
                        if available:
                            array_name = case + "-" + method
                            expected_array_names.add(array_name)
                            mask = arrays[array_name]
                            require(mask.dtype == bool and np.array_equal(mask, tile_truth),
                                    "returned mask does not match tile truth")
                            map_count += 1
                            pixels = mask.repeat(block, 0).repeat(block, 1)
                            union = int((pixels | truth).sum())
                            iou = int((pixels & truth).sum()) / union if union else None
                            require(row.get("map_matches_tile_truth") is True and
                                    row.get("missed_pixels") == int((truth & ~pixels).sum()) and
                                    row.get("extra_pixels") == int((pixels & ~truth).sum()) and
                                    row.get("pixel_iou") == iou, "derived map metrics mismatch")
                        else:
                            require(module is B and int(tile_truth.sum()) > parameter,
                                    "unexpected missing map")
                            require(all(row.get(key) is None for key in
                                        ("map_matches_tile_truth", "missed_pixels", "extra_pixels", "pixel_iou")),
                                    "unavailable-map metrics must be null")
                    require(len(set(received_hashes)) == 1, "methods were not paired on identical received RGB")
                    if case == "intact":
                        require(not truth.any() and next(iter(received_hashes)) == source.get("prepared_rgb_sha256"),
                                "intact input differs from prepared RGB")
                require(len(set(map(json.dumps, common_parameters))) == len(CASES),
                        "operator parameters differ across methods")
                require(set(arrays.files) == expected_array_names, "missing or extra map arrays")

        archive_artifacts = {name for name in members if name.startswith("artifacts/")}
        require(archive_artifacts == expected_artifacts, "artifact matrix contains missing/extra members")
        analysis = _derive_analysis(ids, index, setup_index,
                                   repetitions=bootstrap_repetitions, seed=bootstrap_seed)
        out.mkdir(parents=True, exist_ok=False)
        result = {
            "schema": "adapted-validation-v2-receipt-audit",
            "protocol": "adapted-validation-v2",
            "archives": archives,
            "images": len(ids),
            "rows": len(rows),
            "configurations": list(METHODS),
            "signatures_checked": signature_count,
            "maps_checked": map_count,
            "independent_pixel_replay": False,
            "issuer_identity_authenticated": False,
            "limits": [
                "Returned archive rows, signatures, and maps checked; original input/received pixels were not replayed.",
                "Signature verification is against the returned key; the key issuer is not authenticated.",
                "Synthetic tests exercise plumbing only and are not medical-image results.",
                "Validation outcomes are development evidence, not confirmation or patient-level inference.",
                "Unavailable maps are reported as abstentions and not scored as zero IoU.",
            ],
            "descriptive_analysis": analysis,
        }
        (out / "audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        (out / "analysis.json").write_text(json.dumps(analysis, indent=2) + "\n", encoding="utf-8")
        _write_csv(out / "metrics.csv", analysis["groups"])
        _write_csv(out / "paired_comparisons.csv", analysis["paired_comparisons"])
        _write_csv(out / "setup.csv", analysis["setup"])
        return result
    finally:
        stack.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parts", nargs="+", type=Path)
    parser.add_argument("--cohort", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--bootstrap-repetitions", type=int, default=10000)
    parser.add_argument("--bootstrap-seed", type=int, default=5101)
    args = parser.parse_args()
    result = review(args.parts, args.cohort, args.out, expected_images=500,
                    bootstrap_repetitions=args.bootstrap_repetitions,
                    bootstrap_seed=args.bootstrap_seed)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
