#!/usr/bin/env python3
"""v3 validation battery: multi-scale and irregular edits on the fixed 500-image split.

This is the companion to ``experiment_adapted_validation_v2.py``. The v2 battery ranks
grid resolutions on two fixed ``32 x 32`` squares; this one asks whether those rankings
survive edit *shape* and *size*, and in particular whether ``bounded289`` abstains above
its radius and answers below it on real medical pixels rather than synthetic ones.

It reuses the v2 safeguards verbatim rather than reimplementing them:

* the cohort manifest SHA-256 is pinned, and a mismatch refuses to start;
* ``test_accessed`` is hard-coded ``False``; validation images only;
* two explicit attestations are required;
* an existing output directory is never overwritten;
* the same five configurations, the same tile digests, the same pixel-truth rule.

Usage (the owner runs this; it needs the prepared validation pixels):
    python scripts/experiment_multiscale_edits_v3.py \\
        --preparation prepared/manifest.json \\
        --cohort  prepared/cohort.json \\
        --out     runs/v3-multiscale \\
        --source-image-license-reviewed --authorize-validation-only-run

Exit 0 on success, 2 if any invariant was violated (the run is then unusable).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image, __version__ as pillow_version
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from src import binary_signed_grid as G, bounded_syndrome as B
from src import multiscale_edits as E

CONFIGS = (
    ("full4", G, 4, 4, None),
    ("full8", G, 8, 8, None),
    ("full16", G, 16, 16, None),
    ("full32", G, 32, 32, None),
    ("bounded289", B, 289, 4, "accelerated"),
)
CASES = E.CONDITIONS
FIXED_COHORT_SHA256 = "c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42"
FIXED_SPLIT_COUNTS = {"train": 1500, "validation": 500, "test": 500}
FIXED_IMAGES = 500

def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def _verify_cohort(cohort_path: Path, preparation: Path) -> list[dict]:
    """Reuse the v2 discipline: pinned digest, pinned split counts, preparation agreement.

    ``preparation`` is the directory written by ``prepare_adapted_validation_v2.py``; its
    ``preparation.json`` carries the selected rows and the per-image prepared-RGB digests.
    Returns the 500 validation rows in cohort order.
    """
    raw = cohort_path.read_bytes()
    if _sha256(cohort_path) != FIXED_COHORT_SHA256:
        raise SystemExit(
            f"cohort manifest digest mismatch:\n  expected {FIXED_COHORT_SHA256}\n"
            f"  actual   {_sha256(cohort_path)}\nRefusing to run against a different cohort.")
    cohort = json.loads(raw)
    rows = cohort.get("selected", [])
    counts = {split: sum(row.get("split") == split for row in rows)
              for split in ("train", "validation", "test")}
    if counts != FIXED_SPLIT_COUNTS:
        raise SystemExit(f"split counts {counts} != pinned {FIXED_SPLIT_COUNTS}")

    manifest = preparation / "preparation.json"
    if not manifest.is_file():
        raise SystemExit(f"preparation manifest not found: {manifest}")
    prepared = json.loads(manifest.read_bytes())
    if prepared.get("cohort_sha256") != FIXED_COHORT_SHA256:
        raise SystemExit("preparation was built from a different cohort")
    if prepared.get("ready_for_validation") is not True:
        raise SystemExit("preparation is not marked ready_for_validation")
    attest = prepared.get("authorization_attestations", {})
    if not (attest.get("source_image_license_reviewed") and
            attest.get("validation_preparation_authorized")):
        raise SystemExit("preparation lacks the source/licence attestations")
    if [{k: r.get(k) for k in entry} for r, entry in zip(prepared["selected"], rows)] != rows:
        raise SystemExit("preparation/cohort membership mismatch")

    selected = [row for row in prepared["selected"] if row.get("split") == "validation"]
    if len(selected) != FIXED_IMAGES:
        raise SystemExit(f"validation split has {len(selected)} images, expected {FIXED_IMAGES}")
    if len({row["image_id"] for row in selected}) != FIXED_IMAGES:
        raise SystemExit("duplicate validation image IDs")
    return selected

def _expand(mask, block: int) -> np.ndarray:
    """Expand a tile-level boolean mask to pixels. ``failed_blocks`` is a mask, not a list."""
    return np.repeat(np.repeat(np.asarray(mask, bool), block, axis=0), block, axis=1)

def dispatch_violations(by_case_tiles: dict, seen_pixels: dict) -> list[dict]:
    """Check that the six labelled conditions really were six different edits.

    The first real M1 run produced six groups of rows per image with six different
    ``case`` labels and six identical sets of numbers, because the condition name never
    reached ``E.operator`` and every label resolved through the seed to the same
    operator. Nothing flagged it. These checks are the flag.

    Two conditions producing byte-identical output on the same image is a direct proof
    that at least one label did not apply. The tile-count check is the weaker signal for
    the case where the seed stops reaching the operator at all: labels differ, counts do
    not. Note that a *constant count across images* is not a defect -- a 16x16 copy is
    always 20 tiles on the 4-pixel grid -- so only cross-condition identity is flagged.

    Extracted from ``run`` so the regression test can drive the shipped code rather than
    a restatement of it.
    """
    found = []
    if len(seen_pixels) > 1:
        names = sorted(seen_pixels)
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                shared = seen_pixels[first] & seen_pixels[second]
                if shared:
                    found.append({
                        "reason": "two conditions produced identical pixels on the same "
                                  "image; the case was not applied",
                        "cases": [first, second], "count": len(shared)})
    if len(by_case_tiles) > 1 and len({frozenset(v) for v in by_case_tiles.values()}) == 1:
        found.append({
            "reason": "every condition changed an identical set of tile counts; the case "
                      "name is probably not reaching the operator",
            "cases": sorted(by_case_tiles)})
    return found

def run(preparation: Path, cohort: Path, out: Path, *, authorization: dict) -> dict:
    # An output directory nested inside the preparation directory is a contradiction
    # the notebooks actually shipped: preparation was written to OUT/preparation, so by
    # the time the runner checked OUT it existed, and the run aborted at 170 s on every
    # fresh Kaggle session before a single image was edited. The refusal is correct; the
    # paths were not. Fail with the reason instead of letting a caller believe it was a
    # stale-results problem.
    if preparation == out or out in preparation.parents:
        raise SystemExit(
            f"output directory {out} is inside the preparation directory {preparation}; "
            "the runner creates its output directory, so it cannot live inside a "
            "directory that already exists. Point --out somewhere that does not exist yet.")
    if out.exists():
        raise SystemExit(f"refusing to overwrite existing output directory: {out}")

    if not all(authorization.values()):
        raise SystemExit(f"both attestations are required; got {authorization}")
    selected = _verify_cohort(cohort, preparation)
    prepared_dir = preparation / "prepared"
    out.mkdir(parents=True)

    key = Ed25519PrivateKey.generate()
    public_key = key.public_key()
    key_bytes = public_key.public_bytes(serialization.Encoding.Raw,
                                        serialization.PublicFormat.Raw)

    rows, violations = [], []
    by_case_tiles, seen_pixels = {}, {}
    started = time.time()
    for index, entry in enumerate(selected):
        if (index + 1) % 50 == 0 or index == 0:
            elapsed = time.time() - started
            print(f'Multiscale {index + 1}/{len(selected)} images, {len(rows)} rows, {elapsed:.0f}s elapsed', flush=True)
        image_id = entry["image_id"]
        path = prepared_dir / (image_id + ".png")
        if not path.is_file():
            violations.append({"image_id": image_id, "reason": "prepared_image_missing"})
            continue
        with Image.open(path) as handle:
            rgb = np.array(handle.convert("RGB"))
        if rgb.shape != (512, 512, 3):
            violations.append({"image_id": image_id, "reason": f"geometry {rgb.shape}"})
            continue
        if hashlib.sha256(rgb.tobytes()).hexdigest() != entry.get("prepared_rgb_sha256"):
            violations.append({"image_id": image_id, "reason": "prepared_rgb_mismatch"})
            continue
        seed = E.SEED_BASE + index
        for case in CASES:
            # `case` MUST be passed. E.operator selects the condition from the seed when
            # name is None, and the seed here is a function of the image index only, so
            # omitting it made every one of the six "conditions" apply the same operator
            # to the same image. The first real run therefore produced six identical
            # groups of rows per image under six different labels, and the whole
            # size-sweep the notebook is built to measure did not exist.
            received, parameters = E.operator(rgb, seed, case)
            truth = np.any(rgb != received, axis=2)
            for name, module, parameter, block, backend in CONFIGS:
                # Only bounded289 carries a tile budget, so only there can an empty
                # fine map be a *refusal*. full4..full32 have no budget: an empty map is
                # a miss on every tile, and counting it as an abstention would let a
                # decoder that never localises anything look like a well-calibrated one.
                budgeted = backend is not None
                kwargs = {"backend": backend} if backend else {}
                evidence = module.sign(rgb, key, index, parameter, block, **kwargs) \
                    if module is B else module.sign(rgb, key, index, block)
                verification = module.verify(received, evidence, public_key, index, block, **kwargs) \
                    if module is B else module.verify(received, evidence, public_key, index, block)
                tile_mask = verification.failed_blocks
                # A "fine map" means the decoder produced a localisation, which is
                # distinct from an intact image (an all-false mask) and from an
                # abstention (no mask at all). This distinction is the paper's point.
                fine = tile_mask is not None and bool(np.asarray(tile_mask).any())
                iou = missed = extra = None
                if fine:
                    expanded = _expand(tile_mask, block)
                    intersection = int(np.logical_and(expanded, truth).sum())
                    union = int(np.logical_or(expanded, truth).sum())
                    iou = intersection / union if union else 1.0
                    missed = int(np.logical_and(truth, ~expanded).sum())
                    extra = int(np.logical_and(expanded, ~truth).sum())
                # The row schema is the contract the notebook reads. `method`, `fine_map`
                # and `changed_tiles_4px` are what is emitted; the notebook asked for
                # `configuration`, `fine` and `changed_tiles`, so the summary cell raised
                # KeyError after the entire 2.1-hour sweep had finished.
                rows.append({
                    "image_id": image_id, "index": index, "case": case,
                    "method": name, "operator_seed": seed,
                    "abstained": bool(not fine and budgeted),
                    "operator_parameters": parameters,
                    "changed_tiles_4px": E.changed_tiles(truth, 4),
                    "evidence_bytes": len(evidence),
                    "verdict": verification.verdict,
                    "fine_map": fine,
                    "pixel_iou": iou,
                    "missed_pixels": missed,
                    "extra_pixels": extra,
                })
                # The tile sweep is only meaningful if the six labelled conditions really
                # are six different edits. When the case was not passed to the operator,
                # all six produced identical pixels under six labels and NOTHING flagged
                # it, so a 2.1-hour run reported a size sweep that did not exist. Record
                # the tile count per (case) and assert the six are distinct.
                by_case_tiles.setdefault(case, set()).add(E.changed_tiles(truth, 4))
                if name == "full4":   # once per (image, case), not once per config
                    seen_pixels.setdefault(case, set()).add(
                        hashlib.sha256(received.tobytes()).hexdigest())
                if name == "bounded289":
                    over_budget = E.changed_tiles(truth, 4) > 289
                    if over_budget and fine:
                        violations.append({"image_id": image_id, "case": case,
                                           "reason": "answered above t=289"})
                    if not over_budget and not fine and case != "ellipse_inpaint":
                        violations.append({"image_id": image_id, "case": case,
                                           "reason": "abstained below t=289"})

    violations.extend(dispatch_violations(by_case_tiles, seen_pixels))

    summary = {
        "schema": "adapted-validation-v3-multiscale-summary",
        "completed": True,
        "images": len(selected),
        "methods": len(CONFIGS),
        "cases": list(CASES),
        "rows": len(rows),
        "test_accessed": False,
        "invariant_violations": len(violations),
        "violation_details": violations[:50],
        "public_key_sha256": hashlib.sha256(key_bytes).hexdigest(),
        "cohort_sha256": FIXED_COHORT_SHA256,
        "preparation_manifest_sha256": _sha256(preparation / "preparation.json"),
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pillow": pillow_version,
            "platform": platform.platform(),
        },
        "authorization": authorization,
        "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "limits": [
            "Wall-clock time is a record of system run time, not cryptographic attestation.",
            "Ground truth is exact decoded-RGB difference, never semantic lesion change.",
            "ellipse_inpaint is a surrogate for localised removal, not validated lesion removal.",
            "Validation split only; the closed holdout and PH2 are untouched.",
        ],
    }
    (out / "rows.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preparation", required=True, type=Path)
    parser.add_argument("--cohort", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--source-image-license-reviewed", action="store_true", required=True)
    parser.add_argument("--authorize-validation-only-run", action="store_true", required=True)
    args = parser.parse_args()
    summary = run(args.preparation, args.cohort, args.out, authorization={
        "source_image_license_reviewed": args.source_image_license_reviewed,
        "validation_run_authorized": args.authorize_validation_only_run,
    })
    print(json.dumps({k: v for k, v in summary.items() if k != "violation_details"}, indent=2))
    if summary["invariant_violations"]:
        raise SystemExit(2)
    return 0

if __name__ == "__main__":
    sys.exit(main())
