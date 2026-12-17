#!/usr/bin/env python3
"""Build the Kaggle notebook: run the full C3 external-cohort screening.

This notebook runs ``scripts/prepare_external_isic2020.py`` as a Kaggle notebook.
It loads the ISIC 2019 reference images and the SIIM-ISIC 2020 training images
and metadata, applies the gate-doc protocol (ID exclusion + pHash/dHash at
Hamming ≤ 8, drop flagged images + patient clusters), and writes
``external_isic2020_manifest.json`` with its SHA-256.

The screening functions (pHash, dHash, hamming, screen_cohort, write_manifest)
are embedded inline so the notebook is self-contained — it does not depend on
the repo's scripts directory being present on Kaggle.

Usage:  python scripts/build_prepare_external_isic2020_notebook.py
"""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "kaggle_prepare_external_isic2020.ipynb"

# Fixed before the run.
SUBSET_IMAGES = 5000
HAMMING_THRESHOLD = 8
SEED = 20201127


def _module_closure(seeds: tuple[str, ...]) -> list[str]:
    """Compute the import closure of the src modules the notebook needs."""
    import ast
    src = ROOT / "src"
    seen: set[str] = set()
    queue = list(seeds)
    while queue:
        name = queue.pop()
        if name in seen:
            continue
        path = src / f"{name}.py"
        if not path.is_file():
            raise FileNotFoundError(f"bundle seed {name!r} has no module at {path}")
        seen.add(name)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                head = node.module.split(".")[0]
                if node.level and head not in seen:
                    queue.append(head)
                elif node.module.startswith("src.") and node.module[4:] not in seen:
                    queue.append(node.module[4:])
    return sorted(f"src/{name}.py" for name in seen)


def bundle() -> bytes:
    """A zip of the src modules the notebook bundle includes.

    The screening functions are embedded inline in the notebook cells, so the
    notebook does not strictly need the src modules at screening time. However,
    including them keeps the notebook consistent with the repo's bundle pattern
    and makes the notebook self-contained for any downstream use.
    """
    names = _module_closure(("binary_signed_grid", "bounded_syndrome",
                             "bounded_acceleration", "index_syndrome",
                             "signed_manifest", "sparse_refinement"))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        def _add_frozen(path: Path, arcname: str) -> None:
            info = zipfile.ZipInfo(arcname, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
        _add_frozen(ROOT / "src" / "__init__.py", "src/__init__.py")
        for name in names:
            _add_frozen(ROOT / name, name)
    return buffer.getvalue()


def add(cells: list[dict], kind: str, source: str) -> None:
    cells.append({"cell_type": kind, "metadata": {},
                  "source": source.splitlines(keepends=True)})


def build() -> dict:
    raw = bundle()
    digest = hashlib.sha256(raw).hexdigest()
    cells: list[dict] = []

    add(cells, "markdown", f"""# C3: External cohort screening — SIIM-ISIC 2020

**Purpose:** Run the full gate-doc protocol (`docs/PHASE_C_AUTHORIZATION_GATE.md`)
on Kaggle, where the SIIM-ISIC 2020 image pixels are available. This is the
screening step that must complete **before** the C3 inference notebook runs.

**What it does (in order):**

1. **Exclude every ISIC 2019 image ID** from the SIIM-ISIC 2020 cohort.
2. **pHash + dHash screening at Hamming ≤ 8** against all 2,500 adapted ISIC 2019
   reference images. A SIIM image whose pHash OR dHash is within Hamming distance 8
   of any ISIC 2019 image is flagged. The flagged image **and its entire
   `patient_id` cluster** are dropped.
3. **Seeded, label-blind subsample** to {SUBSET_IMAGES} images if the screened
   corpus exceeds that size.
4. **Write `external_isic2020_manifest.json`** with its SHA-256.

**Perceptual hashing screens for likely near-duplicates; it does not prove zero
image or patient overlap.**

**Bundle SHA-256:** `{digest}`

**Config constants (fixed before the run):**
- `SUBSET_IMAGES = {SUBSET_IMAGES}`
- `HAMMING_THRESHOLD = {HAMMING_THRESHOLD}`
- `SEED = {SEED}`
""")

    # ------------------------------------------------------------------
    # Cell 1: imports and configuration
    # ------------------------------------------------------------------
    add(cells, "markdown", """## 1. Imports and configuration""")

    add(cells, "code", """\
import hashlib
import json
import os
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.fft import dctn

# --- Fixed configuration --------------------------------------------------
SUBSET_IMAGES = 5000
HAMMING_THRESHOLD = 8
SEED = 20201127

# --- Kaggle data paths ---------------------------------------------------
# These are STARTING guesses. Auto-discovery below finds the correct paths
# regardless of how Kaggle mounts the datasets, including zip extraction.
ISIC2019_COHORT_JSON = "/kaggle/input/isic-2019/adapted-isic2019-cohort-v1.json"
ISIC2019_IMAGES_DIR = "/kaggle/input/isic-2019/train-image"

SIIM_CSV = "/kaggle/input/siim-isic-2020/train.csv"
SIIM_IMAGES_DIR = "/kaggle/input/siim-isic-2020/train"

# Output
OUT_MANIFEST = "/kaggle/working/external_isic2020_manifest.json"
EXTRACT_DIR = "/kaggle/working/extracted"


def extract_all_zips():
    \"\"\"Extract every .zip under /kaggle/input to /kaggle/working/extracted.
    Kaggle datasets often ship images inside zip archives; this makes them
    searchable. Returns the extraction directory.\"\"\"
    Path(EXTRACT_DIR).mkdir(parents=True, exist_ok=True)
    zip_count = 0
    for path in sorted(Path("/kaggle/input").rglob("*.zip")):
        print(f"Extracting {path.name}...")
        with zipfile.ZipFile(path) as zf:
            zf.extractall(EXTRACT_DIR)
        zip_count += 1
    if zip_count:
        print(f"Extracted {zip_count} zip archives to {EXTRACT_DIR}")
    return EXTRACT_DIR


def find_isic_image_dirs():
    \"\"\"Find ALL directories containing ISIC_*.jpg files under
    /kaggle/input AND the extraction directory. Returns a list of dir paths.\"\"\"
    dirs = set()
    for root in [Path("/kaggle/input"), Path(EXTRACT_DIR)]:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.jpg")):
            if path.is_file() and path.stem.startswith("ISIC_"):
                dirs.add(str(path.parent))
    return sorted(dirs)


def best_dir_for_names(name_set, candidates):
    \"\"\"Among candidate directories, return the one that contains the most
    files whose stems are in name_set. Returns (dir_path, count).\"\"\"
    best, best_count = None, 0
    for d in candidates:
        count = 0
        for f in Path(d).glob("*.jpg"):
            if f.stem in name_set:
                count += 1
        if count > best_count:
            best, best_count = d, count
    return best, best_count


def find_isic2019_images(cohort_ids):
    \"\"\"Given the cohort image_id set, find the directory that contains the
    most cohort images.\"\"\"
    if Path(ISIC2019_IMAGES_DIR).is_dir():
        count = sum(1 for f in Path(ISIC2019_IMAGES_DIR).glob("*.jpg")
                    if f.stem in set(cohort_ids))
        if count > 0:
            return str(Path(ISIC2019_IMAGES_DIR))
    candidates = find_isic_image_dirs()
    best, count = best_dir_for_names(set(cohort_ids), candidates)
    if best is None or count == 0:
        return None
    return best


def find_siim_csv():
    \"\"\"Auto-discover the SIIM-ISIC 2020 train.csv by searching for
    train.csv files under /kaggle/input.\"\"\"
    if Path(SIIM_CSV).is_file():
        return SIIM_CSV
    for path in sorted(Path("/kaggle/input").rglob("train.csv")):
        if path.is_file():
            return str(path)
    return None


def find_siim_images(siim_image_names):
    \"\"\"Given the SIIM image_name set, find the directory that contains the
    most SIIM images.\"\"\"
    if Path(SIIM_IMAGES_DIR).is_dir():
        count = sum(1 for f in Path(SIIM_IMAGES_DIR).glob("*.jpg")
                    if f.stem in set(siim_image_names))
        if count > 0:
            return str(Path(SIIM_IMAGES_DIR))
    candidates = find_isic_image_dirs()
    best, count = best_dir_for_names(set(siim_image_names), candidates)
    if best is None or count == 0:
        return None
    return best


print(f"SUBSET_IMAGES:    {SUBSET_IMAGES}")
print(f"HAMMING_THRESHOLD: {HAMMING_THRESHOLD}")
print(f"ISIC 2019 cohort: {ISIC2019_COHORT_JSON}")
print(f"SIIM CSV:         {SIIM_CSV}")
print(f"SIIM images:      {SIIM_IMAGES_DIR}")
print(f"Output:           {OUT_MANIFEST}")
""")

    # ------------------------------------------------------------------
    # Cell 2: pHash and dHash functions
    # ------------------------------------------------------------------
    add(cells, "markdown", """## 2. Perceptual hash functions""")

    add(cells, "code", '''\
def phash(image):
    """32x32 grayscale Lanczos, orthonormal DCT, top-left 8x8, AC median
    threshold, 64-bit integer. Matches scripts/prepare_external_isic2020.py."""
    gray = image.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    x = np.asarray(gray, dtype=np.float64)
    coeff = dctn(x, norm="ortho")[:8, :8].ravel()
    median = np.median(coeff[1:])
    value = 0
    for bit in coeff > median:
        value = (value << 1) | int(bit)
    return value


def dhash(image, size=8):
    """Difference hash: (size+1)xsize grayscale, compare adjacent columns.
    Returns a 64-bit integer. Matches scripts/prepare_external_isic2020.py."""
    gray = image.convert("L").resize((size + 1, size), Image.BILINEAR)
    a = np.asarray(gray, dtype=np.int16)
    value = 0
    for bit in (a[:, 1:] > a[:, :-1]).flatten():
        value = (value << 1) | int(bit)
    return value


def hamming(a, b):
    return (a ^ b).bit_count()
''')

    # ------------------------------------------------------------------
    # Cell 3: load ISIC 2019 cohort and index images
    # ------------------------------------------------------------------
    add(cells, "markdown", """## 3. Load ISIC 2019 cohort and index reference images""")

    add(cells, "code", '''\
import urllib.request

# Extract any zip archives under /kaggle/input first (images are often
# shipped as .zip files in Kaggle datasets)
extract_all_zips()

# Load the ISIC 2019 cohort JSON — try three locations in order:
# 1. The Kaggle dataset input path
# 2. The working directory (if manually placed)
# 3. Auto-download from GitHub raw (no manual placement needed)
cohort_path = Path(ISIC2019_COHORT_JSON)
if not cohort_path.is_file():
    cohort_path = Path("/kaggle/working/adapted-isic2019-cohort-v1.json")

if not cohort_path.is_file():
    # Auto-download from the repo's GitHub raw URL
    COHORT_URL = (
        "https://raw.githubusercontent.com/chmurali2006/Major-Project/"
        "arena/d6febef3-major-project/deliverables/verification-evidence/"
        "adapted-isic2019-cohort-v1.json"
    )
    print(f"Cohort JSON not found locally. Downloading from GitHub: {COHORT_URL}")
    cohort_path = Path("/kaggle/working/adapted-isic2019-cohort-v1.json")
    with urllib.request.urlopen(COHORT_URL) as response:
        cohort_path.write_bytes(response.read())
    print(f"Downloaded {cohort_path.stat().st_size / 1024:.1f} KB to {cohort_path}")

if not cohort_path.is_file():
    raise FileNotFoundError(
        f"ISIC 2019 cohort JSON not found at {ISIC2019_COHORT_JSON} "
        f"or {cohort_path}, and could not be downloaded from GitHub. "
        f"Check internet connectivity on Kaggle."
    )

cohort = json.loads(cohort_path.read_text(encoding="utf-8"))
selected = cohort.get("selected", [])
isic2019_ids = sorted([row.get("image_id", "") for row in selected if row.get("image_id")])
isic2019_ids_set = set(isic2019_ids)
print(f"ISIC 2019 cohort: {len(isic2019_ids)} image IDs")

# Index all ISIC_* images under the ISIC 2019 images directory
# Use find_isic2019_images(cohort_ids) which matches by actual filename
isic2019_images_dir = Path(find_isic2019_images(isic2019_ids) or ISIC2019_IMAGES_DIR)
if not isic2019_images_dir.is_dir():
    raise FileNotFoundError(
        f"ISIC 2019 images directory not found at {ISIC2019_IMAGES_DIR} "
        f"or via auto-discovery under /kaggle/input. Attach the ISIC 2019 dataset."
    )
print(f"ISIC 2019 images directory: {isic2019_images_dir}")

isic2019_images = {}
for path in sorted(isic2019_images_dir.rglob("*")):
    if path.is_file() and path.suffix.lower() in (".jpg", ".jpeg", ".png", ".JPG"):
        stem = path.stem
        if stem not in isic2019_images:
            isic2019_images[stem] = path

print(f"ISIC 2019 images indexed: {len(isic2019_images)} files")

# Verify cohort IDs are present
cohort_ids_found = sum(1 for i in isic2019_ids if i in isic2019_images)
print(f"Cohort IDs with images: {cohort_ids_found}/{len(isic2019_ids)}")
if cohort_ids_found < len(isic2019_ids):
    missing = [i for i in isic2019_ids if i not in isic2019_images]
    print(f"WARNING: {len(missing)} cohort IDs have no image. First few: {missing[:5]}")
''')

    # ------------------------------------------------------------------
    # Cell 4: load SIIM-ISIC 2020 train.csv and index images
    # ------------------------------------------------------------------
    add(cells, "markdown", """## 4. Load SIIM-ISIC 2020 metadata and index images""")

    add(cells, "code", '''\
import csv

# Load SIIM-ISIC 2020 train.csv — use auto-discovery if the hardcoded path is wrong
siim_csv_path = Path(find_siim_csv() or SIIM_CSV)
if not siim_csv_path.is_file():
    raise FileNotFoundError(
        f"SIIM-ISIC 2020 train.csv not found at {SIIM_CSV} "
        f"or via auto-discovery under /kaggle/input. "
        f"Attach the SIIM-ISIC 2020 competition dataset."
    )
print(f"SIIM CSV path: {siim_csv_path}")

siim_rows = []
with siim_csv_path.open(newline="", encoding="utf-8") as handle:
    for record in csv.DictReader(handle):
        patient = (record.get("patient_id") or "").strip()
        image = (record.get("image_name") or "").strip()
        target = record.get("target")
        if not patient or not image or target not in ("0", "1"):
            continue
        siim_rows.append({
            "patient_id": patient,
            "image_name": image,
            "target": int(target),
        })

print(f"SIIM-ISIC 2020 rows: {len(siim_rows)}")

# Index all ISIC_* images under the SIIM-ISIC 2020 images directory
# Use find_siim_images(image_names) which matches by actual filename
siim_image_names = [r["image_name"] for r in siim_rows]
siim_images_dir = Path(find_siim_images(siim_image_names) or SIIM_IMAGES_DIR)
if not siim_images_dir.is_dir():
    raise FileNotFoundError(
        f"SIIM-ISIC 2020 images directory not found at {SIIM_IMAGES_DIR} "
        f"or via auto-discovery under /kaggle/input. "
        f"Attach the SIIM-ISIC 2020 competition dataset."
    )
print(f"SIIM images directory: {siim_images_dir}")

siim_images = {}
for path in sorted(siim_images_dir.rglob("*")):
    if path.is_file() and path.suffix.lower() in (".jpg", ".jpeg", ".png", ".JPG"):
        stem = path.stem
        if stem not in siim_images:
            siim_images[stem] = path

print(f"SIIM-ISIC 2020 images indexed: {len(siim_images)} files")

# Report missing images
missing_images = [r["image_name"] for r in siim_rows if r["image_name"] not in siim_images]
print(f"SIIM rows with missing images: {len(missing_images)}")
if missing_images:
    print(f"  First few: {missing_images[:5]}")
''')

    # ------------------------------------------------------------------
    # Cell 5: compute ISIC 2019 reference hashes
    # ------------------------------------------------------------------
    add(cells, "markdown", """## 5. Compute ISIC 2019 reference hashes""")

    add(cells, "code", '''\
# Compute pHash and dHash for every ISIC 2019 image in the cohort
isic_phash = {}
isic_dhash = {}
total = len(isic2019_ids)
for idx, ident in enumerate(isic2019_ids):
    if ident not in isic2019_images:
        continue
    path = isic2019_images[ident]
    try:
        with Image.open(path) as im:
            isic_phash[ident] = phash(im)
            isic_dhash[ident] = dhash(im)
    except Exception as exc:
        print(f"warning: could not hash ISIC 2019 image {ident}: {exc}")
    if (idx + 1) % 500 == 0:
        print(f"  hashed {idx + 1}/{total} ISIC 2019 images...")

isic_phash_values = list(isic_phash.values())
isic_dhash_values = list(isic_dhash.values())
print(f"ISIC 2019 reference hashes computed: {len(isic_phash)} pHash, {len(isic_dhash)} dHash")
''')

    # ------------------------------------------------------------------
    # Cell 6: screening — ID exclusion + pHash/dHash
    # ------------------------------------------------------------------
    add(cells, "markdown", f"""## 6. Screen the SIIM-ISIC 2020 cohort

**Step 1: Exclude ISIC 2019 image IDs.** Any SIIM image whose `image_name`
matches an ISIC 2019 cohort `image_id` is dropped outright.

**Step 2: pHash + dHash screening at Hamming ≤ {HAMMING_THRESHOLD}.**
A SIIM image whose pHash OR dHash is within Hamming distance
{HAMMING_THRESHOLD} of any ISIC 2019 reference image is flagged. The flagged
image **and its entire `patient_id` cluster** are dropped, because a
near-duplicate image implies the patient may already appear in ISIC 2019.
""")

    add(cells, "code", '''\
report = {
    "isic2019_id_exclusion": {
        "isic2019_image_count": len(isic2019_ids),
        "siim_rows_dropped_by_id": 0,
    },
    "perceptual_hash_screening": {
        "method": "pHash (32x32 Lanczos, orthonormal DCT, 8x8 AC median) + "
                  "dHash (8+1 x 8 BILINEAR adjacent-column)",
        "hamming_threshold": HAMMING_THRESHOLD,
        "isic2019_reference_images": len(isic_phash),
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
after_id = [r for r in siim_rows if r["image_name"] not in isic2019_ids_set]
report["isic2019_id_exclusion"]["siim_rows_dropped_by_id"] = (
    len(siim_rows) - len(after_id)
)
print(f"After ID exclusion:    {len(after_id)} rows (dropped {len(siim_rows) - len(after_id)} by ID)")

# Step 2: screen SIIM images
flagged_phash = set()
flagged_dhash = set()
flagged_either = set()

screened_count = 0
for idx, row in enumerate(after_id):
    img_name = row["image_name"]
    if img_name not in siim_images:
        continue
    report["perceptual_hash_screening"]["siim_images_screened"] += 1
    path = siim_images[img_name]
    try:
        with Image.open(path) as im:
            sp = phash(im)
            sd = dhash(im)
    except Exception as exc:
        print(f"warning: could not hash SIIM image {img_name}: {exc}")
        continue

    p_flag = any(hamming(sp, ip) <= HAMMING_THRESHOLD for ip in isic_phash_values)
    d_flag = any(hamming(sd, id_) <= HAMMING_THRESHOLD for id_ in isic_dhash_values)

    if p_flag:
        flagged_phash.add(img_name)
    if d_flag:
        flagged_dhash.add(img_name)
    if p_flag or d_flag:
        flagged_either.add(img_name)

    if (idx + 1) % 500 == 0:
        print(f"  screened {idx + 1}/{len(after_id)} SIIM images... "
              f"flagged so far: {len(flagged_either)}")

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

print(f"After hash screening:  {len(screened)} rows")
print(f"Flagged pHash:         {len(flagged_phash)}")
print(f"Flagged dHash:         {len(flagged_dhash)}")
print(f"Flagged either:        {len(flagged_either)}")
print(f"Patient clusters dropped: {len(flagged_patients)}")
''')

    # ------------------------------------------------------------------
    # Cell 7: seeded subsample
    # ------------------------------------------------------------------
    add(cells, "markdown", """## 7. Seeded, label-blind subsample""")

    add(cells, "code", '''\
# Pre-declared sampling scheme: seeded SHA-256 rank of image_name, label-blind.
# Applied only if the screened corpus exceeds SUBSET_IMAGES.

def _rank(row):
    return hashlib.sha256(
        ("external-subset:" + row["image_name"]).encode()
    ).hexdigest()

if len(screened) > SUBSET_IMAGES:
    screened = sorted(screened, key=_rank)[:SUBSET_IMAGES]
    screened.sort(key=lambda r: r["image_name"])

report["missing_images"] = missing_images
report["after_screening"] = {
    "siim_rows_after_id_exclusion": len(after_id),
    "siim_rows_after_hash_screening": len(screened),
    "subset_images": SUBSET_IMAGES,
    "patients_in_subset": len({r["patient_id"] for r in screened}),
    "positive_prevalence": round(
        sum(r["target"] for r in screened) / len(screened), 4) if screened else 0,
}
report["sampling_scheme"] = (
    "Seeded SHA-256 rank of image_name, label-blind. Applied only if the "
    "screened corpus exceeds subset_images. Patient-clustered bootstrap "
    "resamples patients, not images."
)
report["prevalence_weighting"] = (
    "Prevalence recorded in the manifest; no reweighting applied. "
    "The bootstrap is unweighted over patients."
)

print(f"Patients in subset:    {report['after_screening']['patients_in_subset']}")
print(f"Positive prevalence:   {report['after_screening']['positive_prevalence']}")
''')

    # ------------------------------------------------------------------
    # Cell 8: write the manifest
    # ------------------------------------------------------------------
    add(cells, "markdown", """## 8. Write the manifest""")

    add(cells, "code", '''\
manifest = {
    "schema": "external-isic2020-manifest-v1",
    "cohort": "SIIM-ISIC 2020",
    "subset_images": SUBSET_IMAGES,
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

out_path = Path(OUT_MANIFEST)
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(manifest, indent=2) + "\\n", encoding="utf-8")

manifest_sha = hashlib.sha256(out_path.read_bytes()).hexdigest()

print(f"\\nManifest written: {out_path}")
print(f"SHA-256: {manifest_sha}")
print(f"Images: {manifest['images']}")
print(f"Patients: {manifest['patients']}")
print(f"Prevalence: {manifest['positive_prevalence']}")
print("\\nCommit this manifest and its SHA-256 BEFORE running the C3 notebook.")
''')

    nb = {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.11",
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(nb, indent=1) + "\n", encoding="utf-8")
    print(f"Notebook written: {OUT}")
    print(f"Bundle SHA-256: {digest}")


if __name__ == "__main__":
    build()
