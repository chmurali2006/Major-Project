#!/usr/bin/env python3
"""Summarise the two returned Kaggle exports into one machine-generated digest.

The numbers in ``KAGGLE_RETURNS_2026-12-07.md`` and any paper table downstream come from
here, never from typing them by hand. Both exports are read through their own digests so a
substituted file is caught rather than averaged in.

Usage:
    python scripts/summarise_returned_exports.py [--out deliverables/.../digest.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RETURNS = ROOT / "deliverables" / "verification-evidence" / "kaggle-returns-2026-12-07"

# Pinned at receipt. If a re-upload changes any of these, the digest is not the same run.
ARCHIVES = {
    "m1": "615ab666f61a310bee31744a2dbf0732905b3b9d876917f3b9ae4849c12886ff",
    "wam": "ba04bf2ecc4e4605d8228e7a06027fcdcfb574dd34ecadbace284f0b32a76d8b",
}


def _load(prefix: str, returns: Path = RETURNS) -> tuple[dict, list]:
    manifest = json.loads((returns / f"{prefix}-manifest.json").read_text())
    summary = json.loads((returns / f"{prefix}-summary.json").read_text())
    rows = json.loads((returns / f"{prefix}-rows.json").read_text())
    for name in ("rows.json", "summary.json"):
        body = (returns / f"{prefix}-{name}").read_bytes()
        recorded = manifest["files"][name]
        actual = hashlib.sha256(body).hexdigest()
        if actual != recorded:
            raise SystemExit(f"{prefix}/{name}: {actual} != manifest {recorded}")
    return summary, rows


def multiscale_digest(summary: dict, rows: list) -> dict:
    """The size sweep and the abstention exchange, per condition and config."""
    by_case: dict[str, dict[str, list]] = {}
    for row in rows:
        by_case.setdefault(row["case"], {}).setdefault(row["method"], []).append(row)

    conditions = {}
    for case, methods in by_case.items():
        tiles = sorted({r["changed_tiles_4px"] for r in methods.get("full4", [])})
        per_config = {}
        for method, group in methods.items():
            answered = [r for r in group if r["fine_map"]]
            ious = [r["pixel_iou"] for r in answered if r["pixel_iou"] is not None]
            per_config[method] = {
                "images": len(group),
                "answered": len(answered),
                "abstained": sum(1 for r in group if r["abstained"]),
                "mean_iou_when_answered": sum(ious) / len(ious) if ious else None,
            }
        conditions[case] = {"tile_counts": tiles, "configs": per_config}

    # The claim the notebook exists to test: bounded289 refuses above t=289 and answers
    # below it. Recomputed here rather than trusted from the summary.
    breaks = []
    for row in rows:
        if row["method"] != "bounded289" or row["case"] == "ellipse_inpaint":
            continue
        over = row["changed_tiles_4px"] > 289
        if over == bool(row["fine_map"]):
            breaks.append(row["image_id"])

    ellipse = by_case.get("ellipse_inpaint", {}).get("bounded289", [])
    return {
        "rows": len(rows),
        "images": summary["images"],
        "methods": summary["methods"],
        "cases": sorted(by_case),
        "invariant_violations": summary["invariant_violations"],
        "conditions": conditions,
        "abstention_rule_breaks": len(breaks),
        "abstention_rule_audited_rows": sum(
            1 for r in rows if r["method"] == "bounded289" and r["case"] != "ellipse_inpaint"),
        "ellipse_straddle": {
            "images": len(ellipse),
            "answered": sum(1 for r in ellipse if r["fine_map"]),
            "abstained": sum(1 for r in ellipse if r["abstained"]),
        },
    }


def wam_digest(summary: dict, rows: list) -> dict:
    """Fidelity, presence detection, and the per-case localisation response."""
    per_record = sorted({len(r.get("cases", {})) for r in rows})
    families = sorted({c["family"] for r in rows for c in r.get("cases", {}).values()})
    cases = {}
    for name, row in summary["cases"].items():
        auc = row.get("mean_auc")
        cases[name] = {
            "family": row["family"],
            "mean_changed_pixels": row["mean_changed_pixels"],
            "mean_auc": auc,
            # A response below 0.5 is inverted, not weak. Surfaced, not smoothed away.
            "conventional_score": (1 - auc) if auc is not None else None,
            "inverted": bool(auc is not None and auc < 0.5),
            "mean_average_precision": row.get("mean_average_precision"),
        }
    operating = {}
    for key, point in summary.get("operating_points", {}).items():
        operating[key] = {
            "pooled_pixel_auc": point.get("pooled_pixel_auc"),
            "interpretable_as_localisation": point.get("interpretable_as_localisation"),
            "pixel_f1": point.get("pixel_f1"),
            "pixel_iou": point.get("pixel_iou"),
        }
    return {
        "images": summary["images"],
        "case_entries_per_image": per_record,
        "families": families,
        "invariant_violations": summary["invariant_violations"],
        "fidelity": summary["fidelity"],
        "detection": summary["detection"],
        "operating_points": operating,
        "cases": cases,
        "inverted_cases": sorted(n for n, c in cases.items() if c["inverted"]),
    }


def build(returns: Path = RETURNS, archives: dict | None = None) -> dict:
    archives = ARCHIVES if archives is None else archives
    m1_summary, m1_rows = _load("m1", returns)
    wam_summary, wam_rows = _load("wam", returns)
    return {
        "schema": "returned-exports-digest-v1",
        "source_archives": archives,
        "multiscale_edits_v3": multiscale_digest(m1_summary, m1_rows),
        "wam_mit_validation": wam_digest(wam_summary, wam_rows),
        "limits": [
            "Validation split only; no TEST-split, PH2 or external-cohort claim.",
            "Two independent Kaggle sessions; wall-clock is system time, not attestation.",
            "WAM localisation scores below 0.5 are inverted by construction, not weak.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--returns", type=Path, default=RETURNS,
                        help="returns folder to digest (default: the 2026-12-07 evidence)")
    parser.add_argument("--archives", type=json.loads, default=None,
                        help='JSON object pinning the source archive digests, '
                             'e.g. \'{"m1": "...", "wam": "..."}\'')
    args = parser.parse_args()
    out = args.out or (args.returns / "digest.json")
    digest = build(args.returns, args.archives)
    out.write_text(json.dumps(digest, indent=1) + "\n")
    print(f"wrote {out}")
    m1 = digest["multiscale_edits_v3"]
    print(f"  M1 : {m1['rows']} rows, {m1['invariant_violations']} violations, "
          f"ellipse {m1['ellipse_straddle']['answered']}/{m1['ellipse_straddle']['images']} "
          "answered")
    wam = digest["wam_mit_validation"]
    print(f"  WAM: {wam['images']} images, cases/image {wam['case_entries_per_image']}, "
          f"inverted {wam['inverted_cases']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
