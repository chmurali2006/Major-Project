#!/usr/bin/env python3
"""Prepare the SIIM-ISIC 2020 external cohort for patient-clustered validation.

This script runs BEFORE the C3 inference notebook. It produces
``external_isic2020_manifest.json``, which must be committed to the repository
(with its SHA-256) before any inference runs on the screened cohort.

Steps, in order (per ``docs/PHASE_C_AUTHORIZATION_GATE.md``):

1. **Exclude every isic_id present in ISIC 2019.**  SIIM-ISIC 2020 and ISIC 2019
   share the ``ISIC_*`` naming convention.  Any SIIM image whose stem matches an
   ISIC 2019 cohort image_id is dropped outright.

2. **pHash + dHash screening at Hamming ≤ 8** against all 2,500 adapted ISIC 2019
   images.  A SIIM image whose pHash OR dHash is within Hamming distance 8 of any
   ISIC 2019 image is flagged.  **The flagged image and its entire patient_id
   cluster are dropped**, because a near-duplicate image implies the patient
   may already appear in ISIC 2019.

3. **Perceptual hashing screens for likely near-duplicates; it does not prove
   zero image or patient overlap.**  This caveat is stated in the script
   docstring and in every report that cites the manifest.

4. **Pre-declare the patient_id-grouped sampling scheme and prevalence
   weighting** in the manifest before inference.  The manifest records the
   seeded SHA-256 rank subsample rule, the target subset size, and the
   prevalence of the screened cohort.

5. **Commit the manifest and its SHA-256 first.**  The notebook consumes the
   committed manifest; it never recomputes the cohort.

Usage (locally or on Kaggle):

    python scripts/prepare_external_isic2020.py \
        --isic2019-cohort deliverables/verification-evidence/adapted-isic2019-cohort-v1.json \
        --isic2019-images /path/to/isic2019/images \
        --siim-csv /path/to/siim/train.csv \
        --siim-images /path/to/siim/ISIC_*.jpg \
        --out deliverables/verification-evidence/external-isic2020-manifest.json \
        --subset-images 5000

The script writes the manifest and prints its SHA-256.  Commit both the manifest
and record the hash before running the C3 notebook.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

try:
    from scipy.fft import dctn
    _HAS_SCIPY = True
except ImportError:
    _HAS_SCIPY = False


# --- pHash and dHash --------------------------------------------------------

def phash(image: Image.Image) -> int:
    """32×32 grayscale Lanczos, orthonormal DCT, top-left 8×8, AC median
    threshold, 64-bit integer.  Matches ``audit_isic_group_balance.py``."""
    if not _HAS_SCIPY:
        raise ImportError("pHash requires scipy.fft.dctn; install scipy")
    gray = image.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    x = np.asarray(gray, dtype=np.float64)
    coeff = dctn(x, norm="ortho")[:8, :8].ravel()
    median = np.median(coeff[1:])
    value = 0
    for bit in coeff > median:
        value = (value << 1) | int(bit)
    return value


def dhash(image: Image.Image, size: int = 8) -> int:
    """Difference hash: (size+1)×size grayscale, compare adjacent columns.
    Returns a 64-bit integer.  Matches ``prepare_isic.py``."""
    gray = image.convert("L").resize((size + 1, size), Image.BILINEAR)
    a = np.asarray(gray, dtype=np.int16)
    value = 0
    for bit in (a[:, 1:] > a[:, :-1]).flatten():
        value = (value << 1) | int(bit)
    return value


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


# --- cohort loading ---------------------------------------------------------

def load_isic2019_ids(cohort_path: Path) -> list[str]:
    """Return the sorted list of ISIC 2019 image_ids from the frozen cohort."""
    cohort = json.loads(cohort_path.read_text(encoding="utf-8"))
    selected = cohort.get("selected", [])
    ids = [row.get("image_id", "") for row in selected]
    if not ids or any(not i for i in ids):
        raise ValueError("cohort has no image_ids")
    return sorted(ids)


def index_images(image_root: Path) -> dict[str, Path]:
    """Index all ISIC_* images by stem under the given root."""
    index: dict[str, Path] = {}
    for path in sorted(image_root.rglob("*")):
        if path.is_file() and path.suffix.lower() in (".jpg", ".jpeg", ".png", ".JPG"):
            stem = path.stem
            # Prefer train-tree images when multiple candidates exist.
            if stem not in index or "train" not in str(index[stem]).lower():
                index[stem] = path
    return index


def load_siim_rows(csv_path: Path) -> list[dict]:
    """Read SIIM-ISIC 2020 train.csv into a list of dicts."""
    import csv
    rows: list[dict] = []
    with csv_path.open(newline="", encoding="utf-8") as handle:
        for record in csv.DictReader(handle):
            patient = (record.get("patient_id") or "").strip()
            image = (record.get("image_name") or "").strip()
            target = record.get("target")
            if not patient or not image or target not in ("0", "1"):
                continue
            rows.append({
                "patient_id": patient,
                "image_name": image,
                "target": int(target),
            })
    if not rows:
        raise ValueError(f"no valid SIIM rows in {csv_path}")
    return rows


# --- screening --------------------------------------------------------------

def screen_cohort(
    siim_rows: list[dict],
    siim_images: dict[str, Path],
    isic2019_ids: set[str],
    isic2019_images: dict[str, Path],
    subset_images: int,
    hamming_threshold: int = 8,
) -> tuple[list[dict], dict]:
    """Apply ISIC 2019 ID exclusion and pHash/dHash screening.

    Returns (screened_rows, screening_report).
    """
    report: dict = {
        "isic2019_id_exclusion": {
            "isic2019_image_count": len(isic2019_ids),
            "siim_rows_dropped_by_id": 0,
        },
        "perceptual_hash_screening": {
            "method": "pHash (32x32 Lanczos, orthonormal DCT, 8x8 AC median) + "
                      "dHash (8+1 x 8 BILINEAR adjacent-column)",
            "hamming_threshold": hamming_threshold,
            "isic2019_reference_images": len(isic2019_images),
            "siim_images_screened": 0,
            "siim_images_flagged_phash": 0,
            "siim_images_flagged_dhash": 0,
            "siim_images_flagged_either": 0,
            "patient_clusters_dropped": 0,
            "caveat": "Perceptual hashing screens for likely near-duplicates; "
                      "it does not prove zero image or patient overlap.",
        },
    }

    # Step 1: exclude ISIC 2019 IDs
    after_id = [r for r in siim_rows if r["image_name"] not in isic2019_ids]
    report["isic2019_id_exclusion"]["siim_rows_dropped_by_id"] = (
        len(siim_rows) - len(after_id))

    # Step 2: compute ISIC 2019 reference hashes
    isic_phash: dict[str, int] = {}
    isic_dhash: dict[str, int] = {}
    for ident in sorted(isic2019_images):
        if ident not in isic2019_ids:
            continue
        path = isic2019_images[ident]
        try:
            with Image.open(path) as im:
                isic_phash[ident] = phash(im)
                isic_dhash[ident] = dhash(im)
        except Exception as exc:
            print(f"warning: could not hash ISIC 2019 image {ident}: {exc}",
                  file=sys.stderr)

    isic_phash_values = list(isic_phash.values())
    isic_dhash_values = list(isic_dhash.values())

    # Step 2b: screen SIIM images
    flagged_phash: set[str] = set()
    flagged_dhash: set[str] = set()
    flagged_either: set[str] = set()
    missing_images: list[str] = []

    for row in after_id:
        img_name = row["image_name"]
        if img_name not in siim_images:
            missing_images.append(img_name)
            continue
        report["perceptual_hash_screening"]["siim_images_screened"] += 1
        path = siim_images[img_name]
        try:
            with Image.open(path) as im:
                sp = phash(im)
                sd = dhash(im)
        except Exception as exc:
            print(f"warning: could not hash SIIM image {img_name}: {exc}",
                  file=sys.stderr)
            continue

        p_flag = any(hamming(sp, ip) <= hamming_threshold
                     for ip in isic_phash_values)
        d_flag = any(hamming(sd, id_) <= hamming_threshold
                     for id_ in isic_dhash_values)

        if p_flag:
            flagged_phash.add(img_name)
        if d_flag:
            flagged_dhash.add(img_name)
        if p_flag or d_flag:
            flagged_either.add(img_name)

    report["perceptual_hash_screening"]["siim_images_flagged_phash"] = len(flagged_phash)
    report["perceptual_hash_screening"]["siim_images_flagged_dhash"] = len(flagged_dhash)
    report["perceptual_hash_screening"]["siim_images_flagged_either"] = len(flagged_either)

    # Drop flagged images AND their entire patient_id cluster
    flagged_patients = {
        row["patient_id"] for row in after_id
        if row["image_name"] in flagged_either
    }
    report["perceptual_hash_screening"]["patient_clusters_dropped"] = len(flagged_patients)

    screened = [
        r for r in after_id
        if r["image_name"] not in flagged_either
        and r["patient_id"] not in flagged_patients
    ]

    # Step 4: seeded, label-blind subsample (pre-declared)
    def _rank(row: dict) -> str:
        return hashlib.sha256(
            ("external-subset:" + row["image_name"]).encode()).hexdigest()

    if len(screened) > subset_images:
        screened = sorted(screened, key=_rank)[:subset_images]
        screened.sort(key=lambda r: r["image_name"])

    report["missing_images"] = missing_images
    report["after_screening"] = {
        "siim_rows_after_id_exclusion": len(after_id),
        "siim_rows_after_hash_screening": len(screened),
        "subset_images": subset_images,
        "patients_in_subset": len({r["patient_id"] for r in screened}),
        "positive_prevalence": round(
            sum(r["target"] for r in screened) / len(screened), 4) if screened else 0,
    }
    report["sampling_scheme"] = (
        "Seeded SHA-256 rank of image_name, label-blind. Applied only if the "
        "screened corpus exceeds subset_images. Patient-clustered bootstrap "
        "resamples patients, not images.")
    report["prevalence_weighting"] = (
        "Prevalence recorded in the manifest; no reweighting applied. "
        "The bootstrap is unweighted over patients.")

    return screened, report


# --- manifest ---------------------------------------------------------------

def write_manifest(
    screened: list[dict],
    report: dict,
    out_path: Path,
    subset_images: int,
) -> str:
    """Write external_isic2020_manifest.json and return its SHA-256."""
    manifest = {
        "schema": "external-isic2020-manifest-v1",
        "cohort": "SIIM-ISIC 2020",
        "subset_images": subset_images,
        "screening": report,
        "patients": len({r["patient_id"] for r in screened}),
        "images": len(screened),
        "positive_prevalence": round(
            sum(r["target"] for r in screened) / len(screened), 4) if screened else 0,
        "limits": [
            "Perceptual hashing screens for likely near-duplicates; it does not "
            "prove zero image or patient overlap.",
            "SIIM-ISIC 2020 only. Never pooled with ISIC 2019.",
            "The manifest is committed before inference; the notebook consumes it "
            "and never recomputes the cohort.",
        ],
        "selected": [
            {
                "patient_id": r["patient_id"],
                "image_name": r["image_name"],
                "target": r["target"],
            }
            for r in screened
        ],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    digest = hashlib.sha256(out_path.read_bytes()).hexdigest()
    return digest


# --- main -------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--isic2019-cohort", required=True,
                    help="Path to adapted-isic2019-cohort-v1.json")
    ap.add_argument("--isic2019-images", required=True,
                    help="Root directory containing ISIC 2019 images")
    ap.add_argument("--siim-csv", required=True,
                    help="Path to SIIM-ISIC 2020 train.csv")
    ap.add_argument("--siim-images", required=True,
                    help="Root directory containing SIIM-ISIC 2020 ISIC_*.jpg images")
    ap.add_argument("--out", required=True,
                    help="Output path for external_isic2020_manifest.json")
    ap.add_argument("--subset-images", type=int, default=5000,
                    help="Maximum number of screened images (default 5000)")
    ap.add_argument("--hamming-threshold", type=int, default=8,
                    help="pHash/dHash Hamming threshold (default 8)")
    args = ap.parse_args()

    if not _HAS_SCIPY:
        print("error: scipy is required for pHash; install it first",
              file=sys.stderr)
        return 2

    cohort_path = Path(args.isic2019_cohort)
    isic2019_ids_list = load_isic2019_ids(cohort_path)
    isic2019_ids = set(isic2019_ids_list)
    print(f"ISIC 2019 cohort: {len(isic2019_ids)} image IDs")

    isic2019_images = index_images(Path(args.isic2019_images))
    print(f"ISIC 2019 images indexed: {len(isic2019_images)} files")

    siim_csv = Path(args.siim_csv)
    siim_rows = load_siim_rows(siim_csv)
    print(f"SIIM-ISIC 2020 rows: {len(siim_rows)}")

    siim_images = index_images(Path(args.siim_images))
    print(f"SIIM images indexed: {len(siim_images)} files")

    screened, report = screen_cohort(
        siim_rows, siim_images, isic2019_ids, isic2019_images,
        args.subset_images, args.hamming_threshold,
    )

    after = report["after_screening"]
    print(f"After ID exclusion:    {after['siim_rows_after_id_exclusion']} rows")
    print(f"After hash screening:  {after['siim_rows_after_hash_screening']} rows")
    print(f"Patients in subset:    {after['patients_in_subset']}")
    print(f"Positive prevalence:   {after['positive_prevalence']}")

    out_path = Path(args.out)
    digest = write_manifest(screened, report, out_path, args.subset_images)
    print(f"\nManifest written: {out_path}")
    print(f"SHA-256: {digest}")
    print("\nCommit this manifest and its SHA-256 BEFORE running the C3 notebook.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
