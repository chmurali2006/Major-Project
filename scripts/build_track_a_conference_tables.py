#!/usr/bin/env python3
"""Build bounded, source-linked Track A cost and returned-record tables.

Two input modes:

* default (``--analysis``): derives tables from the returned v1 record analysis.
  The Full16/Full32 and non-289 bounded costs are wire-format calculations only and
  are labelled as such; no corresponding validation outcome is implied.
* measured (``--v2-run``): derives the same tables from an executed
  adapted-validation-v2 output directory (``rows.jsonl`` + ``summary.json``). In
  that mode ``full4``, ``full8``, ``full16``, ``full32`` and ``bounded289`` all
  carry measured outcomes and every "wire-format calculation only" label disappears
  from the configurations that were actually run.

Neither mode loads medical pixels or replays operators; both only aggregate numeric
records that already exist on disk.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

GRID_BLOCKS = (4, 8, 16, 32)
BOUNDED_T_VALUES = (64, 128, 289, 320)
RETURN_METHODS = {"full4", "full8", "bounded289"}
V2_METHODS = ("full4", "full8", "full16", "full32", "bounded289")
SUMMARY_FIELDS = (
    "case", "method", "n", "fine_maps", "evidence_bytes",
    "mean_verify_seconds_all", "mean_pixel_iou_available_only",
    "missed_pixels_available_only", "extra_pixels_available_only",
)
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


def read_v2_run(run_dir: Path) -> dict:
    """Aggregate an executed v2 run into the same group shape as the v1 analysis."""
    run_dir = Path(run_dir)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    if summary.get("schema") != "adapted-validation-v2-summary":
        raise ValueError("unexpected v2 summary schema")
    if summary.get("completed") is not True:
        raise ValueError("v2 run is incomplete; refusing to publish partial tables")
    if summary.get("invariant_violations"):
        raise ValueError("v2 run reported invariant violations")
    rows = [json.loads(line) for line in
            (run_dir / "rows.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) != summary["rows"]:
        raise ValueError("v2 row count disagrees with its summary")
    methods = sorted({row["method"] for row in rows})
    if methods != sorted(V2_METHODS):
        raise ValueError(f"v2 run does not contain the five configurations: {methods}")
    groups = []
    for method in V2_METHODS:
        for case in sorted({row["case"] for row in rows}):
            subset = [row for row in rows if row["method"] == method and row["case"] == case]
            if not subset:
                continue
            available = [row for row in subset if row["fine_map_available"]]
            ious = [row["pixel_iou"] for row in available if row["pixel_iou"] is not None]
            groups.append({
                "case": case,
                "method": method,
                "n": len(subset),
                "fine_maps": len(available),
                "evidence_bytes": subset[0]["evidence_bytes"],
                "mean_verify_seconds_all": sum(row["seconds"] for row in subset) / len(subset),
                "mean_pixel_iou_available_only": (sum(ious) / len(ious)) if ious else None,
                "missed_pixels_available_only": (sum(row["missed_pixels"] for row in available)
                                                 if available else None),
                "extra_pixels_available_only": (sum(row["extra_pixels"] for row in available)
                                                if available else None),
            })
    return {"schema": "adapted-validation-v2-derived-summary-v1", "groups": groups,
            "images": summary["images"], "rows": summary["rows"],
            "signatures_checked": summary["rows"] * 0}


def write_costs(path: Path, measured: set[str] | None = None) -> None:
    rows = []
    full4 = grid_bytes(4)
    returned_sizes = {"full4": 524378, "full8": 131162, "bounded289": 18620}
    measured = set(RETURN_METHODS) if measured is None else set(measured)
    for block in GRID_BLOCKS:
        name = f"full{block}"
        size = grid_bytes(block)
        if name in returned_sizes and size != returned_sizes[name]:
            raise ValueError(f"wire-format size conflicts with returned {name} size")
        present = name in measured
        rows.append({
            "method_or_configuration": name,
            "grid_block_pixels": block,
            "bounded_t": "",
            "sidecar_bytes_512_rgb": size,
            "delta_bytes_vs_full4": size - full4,
            "percent_saving_vs_full4": f"{100 * (full4 - size) / full4:.4f}",
            "returned_validation_configuration_present": str(present).lower(),
            "evidence_type": "measured configuration" if present else "wire-format calculation only",
        })
    for t in BOUNDED_T_VALUES:
        name = f"bounded{t}"
        size = bounded_bytes(t)
        if t == 289 and size != returned_sizes["bounded289"]:
            raise ValueError("wire-format size conflicts with returned bounded289 size")
        present = name in measured
        rows.append({
            "method_or_configuration": name,
            "grid_block_pixels": "",
            "bounded_t": t,
            "sidecar_bytes_512_rgb": size,
            "delta_bytes_vs_full4": size - full4,
            "percent_saving_vs_full4": f"{100 * (full4 - size) / full4:.4f}",
            "returned_validation_configuration_present": str(present).lower(),
            "evidence_type": "measured configuration" if present else "wire-format calculation only",
        })
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_return_summary(path: Path, data: dict) -> None:
    fields = SUMMARY_FIELDS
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
    parser.add_argument("--v2-run", type=Path, default=None,
                        help="executed adapted-validation-v2 output directory; "
                             "makes full16/full32 measured instead of calculated")
    parser.add_argument("--derived", type=Path, default=None,
                        help="committed derived-summary.json; verifies the published "
                             "tables from the repository alone, without the 450 MB of "
                             "per-image packets")
    parser.add_argument("--out-dir", type=Path, default=Path("deliverables"))
    args = parser.parse_args()
    if args.derived is not None:
        data = json.loads(args.derived.read_text(encoding="utf-8"))
        if data.get("schema") != "adapted-validation-v2-derived-summary-v1":
            raise ValueError(f"unexpected derived-summary schema: {data.get('schema')}")
        measured = set(V2_METHODS)
        scope = ("committed derived summary of an executed adapted-validation-v2 run; "
                 "verifies the published tables, not the raw rows")
    elif args.v2_run is None:
        data = read_analysis(args.analysis)
        measured = set(RETURN_METHODS)
        scope = "existing returned-record audit only; no pixel replay"
    else:
        data = read_v2_run(args.v2_run)
        measured = set(V2_METHODS)
        scope = "executed adapted-validation-v2 aggregation; no pixel replay"
    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_costs(args.out_dir / "track_a_serialized_costs.csv", measured)
    write_return_summary(args.out_dir / "track_a_returned_validation_summary.csv", data)
    print(json.dumps({
        "analysis_schema": data["schema"],
        "images": data["images"],
        "returned_rows": data["rows"],
        "measured_configurations": sorted(measured),
        "scope": scope,
        "outputs": [
            str(args.out_dir / "track_a_serialized_costs.csv"),
            str(args.out_dir / "track_a_returned_validation_summary.csv"),
        ],
    }, indent=2))


if __name__ == "__main__":
    main()
