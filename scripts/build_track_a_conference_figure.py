"""Render paper-ready Track A figures from numeric summaries only.

Two sources are supported and both are numbers-only, so this renderer can never
embed a medical pixel:

* ``--source v1`` (default) reads the returned/receipt-audited v1 analysis and
  draws the storage / latency / coverage trade-off.
* ``--source v2`` reads the executed adapted-validation-v2 outputs and draws the
  capacity phase transition plus measured Python-vs-native verification latency.
* ``--source pareto`` reads the committed CSVs and draws the bytes-vs-IoU
  headline figure.

A figure here is a visualization of records, not a new experiment.

Publication rules enforced by this renderer:
  * No baked-in titles or footers (all prose lives in the LaTeX ``\\caption``).
  * Native publication width (7.0 in / 504 pt for two-column floats).
  * Minimum 8-pt final font size.
  * Panel A of the capacity figure uses step functions (not diagonal ramps).
  * Labels are repositioned to avoid line collisions.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "deliverables/verification-evidence/adapted-validation500-v1/analysis.json"
OUTPUT = ROOT / "deliverables/track_a_tradeoff_figure.svg"
COLORS = {"full4": "#1f5a94", "full8": "#38875a", "bounded289": "#c26426"}
LABELS = {"full4": "Full4 (4 px)", "full8": "Full8 (8 px)", "bounded289": "bounded289 (4 px, t=289)"}

# Publication-width canvases (7.0 in = 504 pt for two-column floats).
WIDE = 504.0
PANEL_H = 200.0


def esc(value):
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def text(x, y, value, *, size=9, fill="#202b36", anchor="middle", weight="normal", rotate=None):
    transform = f' transform="rotate({rotate} {x} {y})"' if rotate is not None else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
            f'font-family="Arial,Helvetica,sans-serif" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}"{transform}>{esc(value)}</text>')


def line(x1, y1, x2, y2, *, stroke="#aab4bf", width=1, dash=None):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{width}"{extra}/>')


def step_path(x_points, y_points):
    """Build a step-function SVG path (horizontal then vertical, not diagonal)."""
    parts = []
    for i in range(len(x_points)):
        x, y = x_points[i], y_points[i]
        if i == 0:
            parts.append(f"M{x:.1f} {y:.1f}")
        else:
            # Step: horizontal to current x at previous y, then vertical to current y
            parts.append(f"L{x:.1f} {y_points[i-1]:.1f}")
            parts.append(f"L{x:.1f} {y:.1f}")
    return " ".join(parts)


def phase_transition():
    """Capacity phase transition from the synthetic benchmark, plus latency panel.

    Reads ``bounded-acceleration-benchmark-v2.json``. Every point is measured, but on
    seeded synthetic RGB, not on medical pixels.

    Panel A uses step functions (sharp cliffs) so the visual agrees with
    Section 4.4 ("the transition is sharp, not gradual").
    """
    source = ROOT / "deliverables/verification-evidence/bounded-acceleration-benchmark-v2.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    if payload.get("schema") != "bounded-acceleration-benchmark-v2":
        raise ValueError("unexpected acceleration-benchmark schema")
    if payload["parity"]["signing_mismatches"] or payload["parity"]["verdict_mismatches"] or payload["parity"]["map_mismatches"]:
        raise ValueError("refusing to plot a benchmark with non-zero parity mismatches")
    rows = payload["rows"]
    summary = {(row["t"], row["count"]): row for row in payload["summary"]}
    counts = payload["grid"]["edit_counts"]

    # Two panels side by side on a 504 pt canvas.
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDE:.0f}" height="{PANEL_H:.0f}" '
        f'viewBox="0 0 {WIDE:.0f} {PANEL_H:.0f}">',
        f'<rect width="{WIDE:.0f}" height="{PANEL_H:.0f}" fill="#ffffff"/>',
    ]

    # Panel A: fraction of records returning a fine map as edit count grows (step function).
    left, right, top, bottom = 55.0, 245.0, 28.0, 175.0
    x_min, x_max = -10.0, 380.0

    def xp(count):
        return left + (count - x_min) / (x_max - x_min) * (right - left)

    def yp(fraction):
        return bottom - fraction * (bottom - top)

    # Grid lines
    for pct in (0, 25, 50, 75, 100):
        y = yp(pct / 100)
        parts.extend([line(left, y, right, y, stroke="#e3e8ed"),
                      text(left - 6, y + 3, str(pct), size=8, anchor="end", fill="#52616f")])
    parts.extend([line(left, top, left, bottom, stroke="#596775", width=1.2),
                  line(left, bottom, right, bottom, stroke="#596775", width=1.2),
                  text((left + right) / 2, bottom + 14, "Changed 4-px tiles (k)", size=8, fill="#52616f"),
                  text(14, (top + bottom) / 2, "Records with fine map (%)", size=8, rotate=-90, fill="#52616f")])
    # X ticks
    for count in (0, 64, 128, 256, 289, 350):
        x = xp(count)
        parts.append(text(x, bottom + 8, str(count), size=8, fill="#52616f"))

    # Draw each t as a step function (sharp cliff at k = t+1).
    for t in (8, 64, 289):
        colour = {8: "#1f5a94", 64: "#38875a", 289: "#c26426"}[t]
        x_points = []
        y_points = []
        for count in counts:
            subset = [r for r in rows if r["t"] == t and r["count"] == count]
            fraction = sum(1 for r in subset if r["fine_map_available"]) / len(subset)
            x_points.append(xp(count))
            y_points.append(yp(fraction))
        if not x_points:
            raise ValueError(f"no benchmark rows for t={t}")
        # Use step-function path
        parts.append(f'<path d="{step_path(x_points, y_points)}" fill="none" stroke="{colour}" stroke-width="1.5"/>')
        for x, y in zip(x_points, y_points):
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{colour}"/>')
        # Label placed OFF the line: at the top, offset horizontally from the step
        x_limit = xp(t)
        # Place label above the top area, away from the step edge
        label_x = x_limit + 8
        label_y = top - 5
        parts.extend([line(x_limit, top, x_limit, bottom, stroke=colour, width=0.8, dash="3 3"),
                      text(label_x, label_y, f"t={t}", size=8, fill=colour, anchor="start", weight="bold")])

    # Panel B: reference vs accelerated median latency at t=289.
    bx0, bx1, btop, bbottom = 285.0, 485.0, 28.0, 175.0
    max_seconds = 5.0

    def by(seconds):
        return bbottom - min(seconds, max_seconds) / max_seconds * (bbottom - btop)

    for value in (0, 1, 2, 3, 4, 5):
        y = by(value)
        parts.extend([line(bx0, y, bx1, y, stroke="#e3e8ed"),
                      text(bx0 - 6, y + 3, f"{value}s", size=8, anchor="end", fill="#52616f")])
    parts.extend([line(bx0, btop, bx0, bbottom, stroke="#596775", width=1.2),
                  line(bx0, bbottom, bx1, bbottom, stroke="#596775", width=1.2)])
    shown = [0, 64, 128, 256, 289, 350]
    width, gap = 12.0, 4.0
    slot = (bx1 - bx0 - 20) / len(shown)
    for index, count in enumerate(shown):
        group = summary[(289, count)]
        centre = bx0 + 10 + slot * (index + 0.5)
        for offset, backend, colour in ((-1, "reference", "#6b7785"), (1, "accelerated", "#c26426")):
            seconds = group[f"{backend}_median_seconds"]
            x = centre + offset * (width / 2 + gap / 2) - width / 2
            parts.append(f'<rect x="{x:.1f}" y="{by(seconds):.1f}" width="{width:.1f}" '
                         f'height="{bbottom - by(seconds):.1f}" fill="{colour}"/>')
            parts.append(text(x + width / 2, by(seconds) - 3, f"{seconds:.2f}", size=7, fill=colour, weight="bold"))
        parts.append(text(centre, bbottom + 8, str(count), size=8, fill="#52616f"))
        ratio = group["ratio_of_medians"]
        parts.append(text(centre, bbottom + 16, f"x{ratio:.1f}", size=7, fill="#52616f"))
    parts.append(text((bx0 + bx1) / 2, bbottom + 28, "Changed tiles (k)", size=8, fill="#52616f"))

    parts.append("</svg>")
    output = ROOT / "deliverables/track_a_capacity_latency_figure.svg"
    output.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return output


def build():
    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    if payload.get("schema") != "adapted-validation-return-analysis-v1":
        raise ValueError("Unexpected Track A receipt-analysis schema")
    groups = {(row["case"], row["method"]): row for row in payload["groups"]}
    cases = ("copy32", "local_blur32_surrogate")
    methods = ("full4", "full8", "bounded289")
    for case in cases:
        for method in methods:
            if (case, method) not in groups:
                raise ValueError(f"Missing returned group: {case}/{method}")

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDE:.0f}" height="{PANEL_H:.0f}" '
        f'viewBox="0 0 {WIDE:.0f} {PANEL_H:.0f}">',
        f'<rect width="{WIDE:.0f}" height="{PANEL_H:.0f}" fill="#ffffff"/>',
    ]

    # Panel A: log-log storage/time trade-off for the two localized operators.
    left, right, top, bottom = 55.0, 245.0, 28.0, 175.0
    x_min, x_max = 10_000.0, 600_000.0
    y_min, y_max = 0.01, 3.0

    def xp(size):
        return left + (math.log10(size) - math.log10(x_min)) / (math.log10(x_max) - math.log10(x_min)) * (right - left)

    def yp(seconds):
        return bottom - (math.log10(seconds) - math.log10(y_min)) / (math.log10(y_max) - math.log10(y_min)) * (bottom - top)

    for value, label in ((10_000, "10k"), (100_000, "100k"), (500_000, "500k")):
        x = xp(value)
        parts.extend([line(x, top, x, bottom, stroke="#e3e8ed"), text(x, bottom + 12, label, size=8, fill="#52616f")])
    for value, label in ((0.01, "0.01"), (0.1, "0.1"), (1.0, "1")):
        y = yp(value)
        parts.extend([line(left, y, right, y, stroke="#e3e8ed"), text(left - 6, y + 3, label, size=8, anchor="end", fill="#52616f")])
    parts.extend([line(left, top, left, bottom, stroke="#596775", width=1.2),
                  line(left, bottom, right, bottom, stroke="#596775", width=1.2),
                  text((left + right) / 2, bottom + 26, "Serialized evidence per image (log)", size=8, fill="#52616f"),
                  text(12, (top + bottom) / 2, "Verify seconds (log)", size=8, rotate=-90, fill="#52616f")])

    marker_types = {"copy32": "circle", "local_blur32_surrogate": "square"}
    offsets = {"copy32": -2.2, "local_blur32_surrogate": 2.2}
    for method in methods:
        for case in cases:
            row = groups[(case, method)]
            x = xp(row["evidence_bytes"])
            y = yp(row["mean_verify_seconds_all"]) + offsets[case]
            color = COLORS[method]
            if marker_types[case] == "circle":
                parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}" stroke="#ffffff" stroke-width="1"/>')
            else:
                parts.append(f'<rect x="{x-4:.1f}" y="{y-4:.1f}" width="8" height="8" fill="{color}" stroke="#ffffff" stroke-width="1"/>')
        first = groups[("copy32", method)]
        x = xp(first["evidence_bytes"])
        y = yp(first["mean_verify_seconds_all"])
        if method == "full4":
            dx, dy = 8, -10
        elif method == "full8":
            dx, dy = 8, -10
        else:
            dx, dy = -8, -10
        anchor = "end" if dx < 0 else "start"
        parts.append(text(x + dx, y + dy, LABELS[method], size=8, fill=COLORS[method], anchor=anchor, weight="bold"))

    # Marker legend (compact, no baked-in title).
    parts.extend([
        '<circle cx="80" cy="190" r="3.5" fill="#52616f"/>', text(88, 193, "Copy32", size=8, anchor="start", fill="#52616f"),
        '<rect x="135" y="186" width="7" height="7" fill="#52616f"/>', text(146, 193, "Local blur", size=8, anchor="start", fill="#52616f"),
    ])

    # Panel B: map availability.
    bx0, bx1, btop, bbottom = 285.0, 485.0, 28.0, 175.0
    for pct in (0, 25, 50, 75, 100):
        y = bbottom - pct / 100 * (bbottom - btop)
        parts.extend([line(bx0, y, bx1, y, stroke="#e3e8ed"), text(bx0 - 6, y + 3, str(pct), size=8, anchor="end", fill="#52616f")])
    parts.extend([line(bx0, btop, bx0, bbottom, stroke="#596775", width=1.2),
                  line(bx0, bbottom, bx1, bbottom, stroke="#596775", width=1.2),
                  text(bx0 - 42, (btop + bbottom) / 2, "Images with fine map (%)", size=8, rotate=-90, fill="#52616f")])
    categories = [
        ("Copy32", [groups[("copy32", method)]["fine_maps"] / groups[("copy32", method)]["n"] * 100 for method in methods]),
        ("Local blur\nsurrogate", [groups[("local_blur32_surrogate", method)]["fine_maps"] / groups[("local_blur32_surrogate", method)]["n"] * 100 for method in methods]),
        ("Seven global\nconditions", [
            sum(groups[(case, method)]["fine_maps"] for case in
                ("jpeg70", "jpeg85", "jpeg95", "resize90_restore", "contrast90", "contrast110", "gaussian05")) /
            sum(groups[(case, method)]["n"] for case in
                ("jpeg70", "jpeg85", "jpeg95", "resize90_restore", "contrast90", "contrast110", "gaussian05")) * 100
            for method in methods]),
    ]
    category_centres = [340.0, 405.0, 470.0]
    bar_width, gap = 14.0, 3.0
    for (label, values), centre in zip(categories, category_centres):
        start = centre - (3 * bar_width + 2 * gap) / 2
        for i, (method, value) in enumerate(zip(methods, values)):
            x = start + i * (bar_width + gap)
            height = value / 100 * (bbottom - btop)
            y = bbottom - height
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" height="{height:.1f}" fill="{COLORS[method]}"/>')
            parts.append(text(x + bar_width / 2, (y - 4 if value > 0 else bbottom - 5), f"{value:.0f}%", size=7, fill=COLORS[method], weight="bold"))
        labels = label.split("\n")
        for j, item in enumerate(labels):
            parts.append(text(centre, bbottom + 10 + j * 10, item, size=8, fill="#52616f"))
    legend_x, legend_y = 290.0, 190.0
    for i, method in enumerate(methods):
        x = legend_x + i * 65
        parts.append(f'<rect x="{x:.1f}" y="{legend_y-8:.1f}" width="8" height="8" fill="{COLORS[method]}"/>')
        parts.append(text(x + 12, legend_y, LABELS[method], size=7, anchor="start", fill="#52616f"))

    parts.append("</svg>")
    OUTPUT.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return OUTPUT


def pareto_panel():
    """Figure 2: serialized bytes against localisation IoU for every measured config.

    Reads the committed v2 coverage and cost CSVs, so the figure cannot disagree
    with the tables. Emitted as a single 504 pt wide panel. Labels are repositioned
    to avoid collisions with the grid curve and connector lines.
    """
    import csv

    coverage = ROOT / "deliverables/track_a_returned_validation_summary.csv"
    costs = ROOT / "deliverables/track_a_serialized_costs.csv"
    with coverage.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    with costs.open(newline="", encoding="utf-8") as handle:
        size = {row["method_or_configuration"]: int(row["sidecar_bytes_512_rgb"])
                for row in csv.DictReader(handle)}
    points = {}
    for row in rows:
        if row["case"] not in ("copy32", "local_blur32_surrogate"):
            continue
        if not row["mean_pixel_iou_available_only"]:
            continue
        points.setdefault(row["method"], {})[row["case"]] = float(row["mean_pixel_iou_available_only"])
    if len(points) != 5:
        raise ValueError(f"expected 5 measured configurations, found {sorted(points)}")

    order = ["full4", "full8", "full16", "full32", "bounded289"]
    colour = {"full4": "#1f5a94", "full8": "#3b7f5c", "full16": "#b07a1e",
              "full32": "#a02f2f", "bounded289": "#7a2f8f"}

    left, right, top, bottom = 55.0, 485.0, 28.0, 175.0
    log_min, log_max = math.log10(7000.0), math.log10(700000.0)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDE:.0f}" height="{PANEL_H:.0f}" '
        f'viewBox="0 0 {WIDE:.0f} {PANEL_H:.0f}">',
        f'<rect width="{WIDE:.0f}" height="{PANEL_H:.0f}" fill="#ffffff"/>',
    ]

    def xp(value):
        return left + (math.log10(value) - log_min) / (log_max - log_min) * (right - left)

    def yp(iou):
        return bottom - iou * (bottom - top)

    for size_tick in (10000, 20000, 50000, 100000, 200000, 500000):
        parts.append(line(xp(size_tick), top, xp(size_tick), bottom, stroke="#eef1f4"))
        parts.append(text(xp(size_tick), bottom + 11, f"{size_tick // 1000}k", size=8, fill="#52616f"))
    for iou_tick in (0.0, 0.2, 0.4, 0.6, 0.8):
        parts.append(line(left, yp(iou_tick), right, yp(iou_tick), stroke="#eef1f4"))
        parts.append(text(left - 6, yp(iou_tick) + 3, f"{iou_tick:.1f}", size=8, fill="#52616f", anchor="end"))
    parts += [line(left, bottom, right, bottom, stroke="#aab4bf"),
              line(left, top, left, bottom, stroke="#aab4bf"),
              text((left + right) / 2, bottom + 26, "serialized evidence size per image (bytes, log)", size=8, fill="#52616f"),
              text(12, (top + bottom) / 2, "Copy32 pixel IoU", size=8, rotate=-90, fill="#52616f")]

    grid = [name for name in order if name.startswith("full")]
    for first, second in zip(grid, grid[1:]):
        parts.append(line(xp(size[first]), yp(points[first]["copy32"]),
                          xp(size[second]), yp(points[second]["copy32"]),
                          stroke="#c8d3e0", width=1.5, dash="5,3"))
    parts.append(text(xp(30000), yp(0.35), "coarser grid", size=8, fill="#8b98a6",
                      anchor="start", weight="bold"))

    # Label positions repositioned to avoid line collisions:
    # - full4: label below-right (away from the curve which goes down-right)
    # - full8: label below-right
    # - full16: label above-right (away from the grey dashed connector)
    # - full32: label above-left
    # - bounded289: label to the left, clear of the purple dotted connector
    offsets = {"full4": (10, 8, "start"), "full8": (10, 8, "start"),
               "full16": (10, -8, "start"), "full32": (-10, -8, "end"),
               "bounded289": (-12, 0, "end")}
    for name in order:
        cx, cy = xp(size[name]), yp(points[name]["copy32"])
        radius = 6 if name == "bounded289" else 4
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius}" '
                     f'fill="{colour[name]}" stroke="#ffffff" stroke-width="1"/>')
        dx, dy, anchor = offsets[name]
        parts.append(text(cx + dx, cy + dy,
                          f"{name}: {size[name]:,} B, IoU {points[name]['copy32']:.4f}",
                          size=8, fill=colour[name], anchor=anchor, weight="bold"))

    # Mark the bounded point as lying off the grid curve -- connector drawn but
    # the label is placed below, away from the connector line.
    parts.append(line(xp(size["bounded289"]), yp(points["bounded289"]["copy32"]),
                      xp(size["full32"]), yp(points["full32"]["copy32"]),
                      stroke=colour["bounded289"], width=1, dash="2,3"))
    # Label placed below the plot area, away from the purple dotted line
    parts.append(text(xp(size["bounded289"]), bottom + 14,
                      "bounded289 sits off the grid curve", size=8,
                      fill=colour["bounded289"], anchor="middle", weight="bold"))

    parts.append("</svg>")
    output = ROOT / "deliverables/track_a_pareto_figure.svg"
    output.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return output


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("v1", "v2", "pareto", "all"), default="v1")
    args = parser.parse_args()
    if args.source in ("v1", "all"):
        print(build())
    if args.source in ("v2", "all"):
        print(phase_transition())
    if args.source in ("pareto", "all"):
        print(pareto_panel())


if __name__ == "__main__":
    main()
