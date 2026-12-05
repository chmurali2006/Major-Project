"""Prepare only the fixed validation RGB inputs for adapted-validation-v2.

The manifest supplies fixed identities/splits. TRAIN/TEST pixels are never
opened, decoded, hashed, or copied by this script. Source pixels remain local.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, __version__ as PILLOW_VERSION

ROOT = Path(__file__).resolve().parents[1]
FIXED_COHORT_SHA256 = "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42"
FIXED_SPLIT_COUNTS = {"train": 1500, "validation": 500, "test": 500}


def prepare(manifest, images, out, *, expected_cohort_sha256=FIXED_COHORT_SHA256,
            expected_split_counts=FIXED_SPLIT_COUNTS, authorization=None):
    manifest, images, out = Path(manifest), Path(images), Path(out)
    if out.exists():
        raise FileExistsError("new output directory required; refusing overwrite")
    if not isinstance(authorization, dict) or authorization.get("source_image_license_reviewed") is not True or authorization.get("validation_preparation_authorized") is not True:
        raise PermissionError("explicit source-license review and validation-preparation authorization required")
    cohort_bytes = manifest.read_bytes()
    digest = hashlib.sha256(cohort_bytes).hexdigest()
    if digest != expected_cohort_sha256:
        raise ValueError("cohort hash does not match the frozen authorized cohort")
    cohort = json.loads(cohort_bytes)
    selected = cohort.get("selected", [])
    counts = {split: sum(row.get("split") == split for row in selected)
              for split in ("train", "validation", "test")}
    if len(selected) != sum(expected_split_counts.values()) or counts != expected_split_counts:
        raise ValueError("frozen cohort membership/split counts mismatch")
    ids = [row.get("image_id") for row in selected]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError("cohort image IDs must be present and unique")

    validation = [row for row in selected if row.get("split") == "validation"]
    wanted = {row["image_id"] for row in validation}
    matches = {image_id: [] for image_id in wanted}
    # Enumerate filenames only, and only retain paths for the fixed validation IDs.
    # No non-validation file is opened or read by this preparation step.
    for path in images.rglob("*"):
        if path.is_file() and path.suffix.lower() in (".jpg", ".jpeg", ".png") and path.stem in wanted:
            matches[path.stem].append(path)
    failures = {image_id: len(paths) for image_id, paths in matches.items() if len(paths) != 1}
    if failures:
        raise ValueError("missing/ambiguous validation IDs; no substitution: " + str(failures))

    out.mkdir(parents=True, exist_ok=False)
    prepared_dir = out / "prepared"
    prepared_dir.mkdir()
    validation_records = {}
    for index, entry in enumerate(validation):
        path = matches[entry["image_id"]][0]
        raw = path.read_bytes()
        with Image.open(path) as source:
            source.load()
            mode, dimensions = source.mode, list(source.size)
            prepared = source.convert("RGB").resize((512, 512), Image.Resampling.BICUBIC)
        target = prepared_dir / (entry["image_id"] + ".png")
        prepared.save(target)
        validation_records[entry["image_id"]] = {
            **entry,
            "source_file_sha256": hashlib.sha256(raw).hexdigest(),
            "source_mode": mode,
            "source_dimensions": dimensions,
            "prepared_rgb_sha256": hashlib.sha256(prepared.tobytes()).hexdigest(),
            "prepared_file_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        }
        if (index + 1) % 100 == 0:
            print(f"Prepared validation {index + 1}/{len(validation)}", flush=True)

    # All split records are retained as fixed metadata, but non-validation
    # records contain no source file/hash/path or prepared-pixel information.
    records = [validation_records.get(row["image_id"], dict(row)) for row in selected]
    result = {
        "schema": "adapted-validation-v2-preparation",
        "cohort_sha256": digest,
        "split_counts": counts,
        "prepared_split": "validation",
        "prepared_images": len(validation),
        "ready_for_validation": True,
        "authorization_attestations": {
            "source_image_license_reviewed": True,
            "validation_preparation_authorized": True,
        },
        "pillow_version": PILLOW_VERSION,
        "preprocessing": "convert RGB then bicubic square 512; no implicit EXIF orientation or normalization",
        "selected": records,
        "limits": [
            "Only fixed validation pixels were opened; TRAIN/TEST pixel files were not opened.",
            "Source hashes record observed bytes and do not authenticate publisher provenance.",
            "No patient-independence or original-author split claim is made.",
            "This is validation/development evidence preparation only, not a confirmatory test set.",
        ],
    }
    (out / "preparation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "images", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--source-image-license-reviewed", action="store_true", required=True,
                        help="attest that the source-image terms permit this local validation preparation")
    parser.add_argument("--authorize-validation-preparation", action="store_true", required=True,
                        help="attest that this validation-only preparation is authorized")
    args = parser.parse_args()
    result = prepare(args.manifest, args.images, args.out, authorization={
        "source_image_license_reviewed": args.source_image_license_reviewed,
        "validation_preparation_authorized": args.authorize_validation_preparation,
    })
    print(json.dumps({"prepared_split": result["prepared_split"],
                      "prepared_images": result["prepared_images"]}, indent=2))


if __name__ == "__main__":
    main()
