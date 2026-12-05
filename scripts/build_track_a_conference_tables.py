#!/usr/bin/env python3
"""Build bounded, source-linked Track A cost and returned-record tables.

This derives compact tables from the existing receipt-audit analysis JSON. It does
not load medical pixels, replay operators, reverify signatures, or create new
experimental results. The Full16/Full32 and non-289 bounded costs are wire-format
calculations only; no corresponding validation outcome is implied.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

GRID_BLOCKS = (4, 8, 16, 32)
BOUNDED_T_VALUES = (64, 128, 289, 320)
RETURN_METHODS = {"full4", "full8", "bounded289"}
EXPECTED_CASES = {
    "intact", "copy32", "local_blur32_surrogate", "jpeg70", "jpeg85",
    "jpeg95", "resize90_restore", "contrast90", "contrast110", "gaussian05",
}


def grid_bytes(block: int, width: int = 512, height: int = 512) -> int:
    if block not in GRID_BLOCKS:
        raise ValueError(f"unsupported grid block: {block}")
    if width <= 0 or height <= 0 or width % block or height % block:
        raise ValueError("dimensions must be positive and exactly block-aligned")
    return 26 + 32 * (width // block) * (height // block) + 64


def bounded_bytes(t: int) -> int:
    if not 1 <= t <= 320:
        raise ValueError("prototype supports 1 <= t <= 320")
    return 28 + 32 + 64 * t + 64


def read_analysis(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "adapted-validation-return-analysis-v1":
        raise ValueError("unexpected analysis schema")
    if (data.get("images"), data.get("rows"), data.get("signatures_checked")) != (500, 15000, 1500):
        raise ValueError("unexpected audited-return dimensions")
    groups = data.get("groups")
    if not isinstance(groups, list) or len(groups) != 30:
        raise ValueError("expected 30 returned method/condition summaries")
    keys = {(g.get("method"), g.get("case")) for g in groups}
    if keys != {(m, c) for m in RETURN_METHODS for c in EXPECTED_CASES}:
        raise ValueError("returned summary matrix differs from expected 3 x 10")
    return data


def write_costs(path: Path) -> None:
    rows = []
    full4 = grid_bytes(4)
    returned_sizes = {"full4": 524378, "full8": 131162, "bounded289": 18620}
    for block in GRID_BLOCKS:
        name = f"full{block}"
        size = grid_bytes(block)
        if name in returned_sizes and size != returned_sizes[name]:
            raise ValueError(f"wire-format size conflicts with returned {name} size")
        rows.append({
            "method_or_configuration": name,
            "grid_block_pixels": block,
            "bounded_t": "",
            "sidecar_bytes_512_rgb": size,
            "delta_bytes_vs_full4": size - full4,
            "percent_saving_vs_full4": f"{100 * (full4 - size) / full4:.4f}",
            "returned_validation_configuration_present": str(name in RETURN_METHODS).lower(),
            "evidence_type": "returned configuration" if name in RETURN_METHODS else "wire-format calculation only",
        })
    for t in BOUNDED_T_VALUES:
        name = f"bounded{t}"
        size = bounded_bytes(t)
        if t == 289 and size != returned_sizes["bounded289"]:
            raise ValueError("wire-format size conflicts with returned bounded289 size")
        rows.append({
            "method_or_configuration": name,
            "grid_block_pixels": "",
            "bounded_t": t,
            "sidecar_bytes_512_rgb": size,
            "delta_bytes_vs_full4": size - full4,
            "percent_saving_vs_full4": f"{100 * (full4 - size) / full4:.4f}",
            "returned_validation_configuration_present": str(t == 289).lower(),
            "evidence_type": "returned configuration" if t == 289 else "wire-format calculation only",
        })
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_return_summary(path: Path, data: dict) -> None:
    fields = (
        "case", "method", "n", "fine_maps", "evidence_bytes",
        "mean_verify_seconds_all", "mean_pixel_iou_available_only",
        "missed_pixels_available_only", "extra_pixels_available_only",
    )
    rows = sorted(data["groups"], key=lambda row: (row["case"], row["method"]))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows({field: row.get(field) for field in fields} for row in rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--analysis",
        type=Path,
        default=Path("deliverables/verification-evidence/adapted-validation500-v1/analysis.json"),
    )
    parser.add_argument("--out-dir", type=Path, default=Path("deliverables"))
    args = parser.parse_args()
    data = read_analysis(args.analysis)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_costs(args.out_dir / "track_a_serialized_costs.csv")
    write_return_summary(args.out_dir / "track_a_returned_validation_summary.csv", data)
    print(json.dumps({
        "analysis_schema": data["schema"],
        "images": data["images"],
        "returned_rows": data["rows"],
        "returned_signatures_checked": data["signatures_checked"],
        "scope": "existing returned-record audit only; no pixel replay",
        "outputs": [
            str(args.out_dir / "track_a_serialized_costs.csv"),
            str(args.out_dir / "track_a_returned_validation_summary.csv"),
        ],
    }, indent=2))


if __name__ == "__main__":
    main()
