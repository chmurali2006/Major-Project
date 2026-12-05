"""Render a paper-ready SVG from the returned Track A receipt-audit summary.

This is a visualization of existing returned-validation records, not a new
experiment or an independent pixel/operator replay.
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


def esc(value):
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def text(x, y, value, *, size=14, fill="#202b36", anchor="middle", weight="normal", rotate=None):
    transform = f' transform="rotate({rotate} {x} {y})"' if rotate is not None else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
            f'font-family="Arial,Helvetica,sans-serif" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}"{transform}>{esc(value)}</text>')


def line(x1, y1, x2, y2, *, stroke="#aab4bf", width=1, dash=None):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{width}"{extra}/>')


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
        '<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="650" viewBox="0 0 1120 650">',
        '<rect width="1120" height="650" fill="#ffffff"/>',
        text(560, 34, "Detached integrity evidence: storage, verification time and map coverage", size=21, weight="bold"),
        text(560, 59, "Returned validation records; 500 images per condition; image-level, not patient-level", size=13, fill="#52616f"),
    ]

    # Panel A: log-log storage/time trade-off for the two localized operators.
    left, right, top, bottom = 95.0, 525.0, 112.0, 418.0
    parts += [text(310, 91, "A  Evidence size vs. verification time", size=16, weight="bold")]
    x_min, x_max = 10_000.0, 600_000.0
    y_min, y_max = 0.01, 3.0

    def xp(size):
        return left + (math.log10(size) - math.log10(x_min)) / (math.log10(x_max) - math.log10(x_min)) * (right - left)

    def yp(seconds):
        return bottom - (math.log10(seconds) - math.log10(y_min)) / (math.log10(y_max) - math.log10(y_min)) * (bottom - top)

    for value, label in ((10_000, "10 kB"), (100_000, "100 kB"), (500_000, "500 kB")):
        x = xp(value)
        parts.extend([line(x, top, x, bottom, stroke="#e3e8ed"), text(x, bottom + 23, label, size=12)])
    for value, label in ((0.01, "0.01"), (0.1, "0.1"), (1.0, "1")):
        y = yp(value)
        parts.extend([line(left, y, right, y, stroke="#e3e8ed"), text(left - 12, y + 4, label, size=12, anchor="end")])
    parts.extend([line(left, top, left, bottom, stroke="#596775", width=1.4),
                  line(left, bottom, right, bottom, stroke="#596775", width=1.4),
                  text((left + right) / 2, bottom + 48, "Serialized evidence per image (log scale)", size=12),
                  text(28, (top + bottom) / 2, "Mean verify seconds (log scale)", size=12, rotate=-90)])

    marker_types = {"copy32": "circle", "local_blur32_surrogate": "square"}
    offsets = {"copy32": -2.2, "local_blur32_surrogate": 2.2}
    for method in methods:
        for case in cases:
            row = groups[(case, method)]
            x = xp(row["evidence_bytes"])
            y = yp(row["mean_verify_seconds_all"]) + offsets[case]
            color = COLORS[method]
            if marker_types[case] == "circle":
                parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6.5" fill="{color}" stroke="#ffffff" stroke-width="1.5"/>')
            else:
                parts.append(f'<rect x="{x-5.5:.1f}" y="{y-5.5:.1f}" width="11" height="11" fill="{color}" stroke="#ffffff" stroke-width="1.3"/>')
        first = groups[("copy32", method)]
        x = xp(first["evidence_bytes"])
        y = yp(first["mean_verify_seconds_all"])
        if method == "full4":
            dx, dy = 10, -13
        elif method == "full8":
            dx, dy = 8, -14
        else:
            dx, dy = -9, -14
        anchor = "end" if dx < 0 else "start"
        parts.append(text(x + dx, y + dy, LABELS[method], size=11, fill=COLORS[method], anchor=anchor, weight="bold"))

    # Marker and colour legends.
    parts.extend([
        '<circle cx="145" cy="496" r="5" fill="#52616f"/>', text(158, 500, "Copy32", size=11, anchor="start"),
        '<rect x="225" y="491" width="10" height="10" fill="#52616f"/>', text(242, 500, "Local blur surrogate", size=11, anchor="start"),
    ])

    # Panel B: map availability, with abstention shown explicitly.
    bx0, bx1, btop, bbottom = 630.0, 1055.0, 125.0, 418.0
    parts.append(text(842, 91, "B  Fine-map availability", size=16, weight="bold"))
    for pct in (0, 25, 50, 75, 100):
        y = bbottom - pct / 100 * (bbottom - btop)
        parts.extend([line(bx0, y, bx1, y, stroke="#e3e8ed"), text(bx0 - 12, y + 4, str(pct), size=12, anchor="end")])
    parts.extend([line(bx0, btop, bx0, bbottom, stroke="#596775", width=1.4),
                  line(bx0, bbottom, bx1, bbottom, stroke="#596775", width=1.4),
                  text(604, (btop + bbottom) / 2, "Images with fine map (%)", size=12, rotate=-90)])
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
    category_centres = [720.0, 850.0, 980.0]
    bar_width, gap = 23.0, 5.0
    for (label, values), centre in zip(categories, category_centres):
        start = centre - (3 * bar_width + 2 * gap) / 2
        for i, (method, value) in enumerate(zip(methods, values)):
            x = start + i * (bar_width + gap)
            height = value / 100 * (bbottom - btop)
            y = bbottom - height
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" height="{height:.1f}" fill="{COLORS[method]}"/>')
            parts.append(text(x + bar_width / 2, (y - 7 if value > 0 else bbottom - 8), f"{value:.0f}%", size=10, fill=COLORS[method], weight="bold"))
        labels = label.split("\n")
        for j, item in enumerate(labels):
            parts.append(text(centre, bbottom + 22 + j * 14, item, size=11))
    legend_x, legend_y = 703.0, 498.0
    for i, method in enumerate(methods):
        x = legend_x + i * 130
        parts.append(f'<rect x="{x:.1f}" y="{legend_y-11:.1f}" width="12" height="12" fill="{COLORS[method]}"/>')
        parts.append(text(x + 18, legend_y, LABELS[method], size=10, anchor="start"))

    parts += [
        line(72, 532, 1048, 532, stroke="#ccd4dc"),
        text(72, 555, "Interpretation:", size=12, anchor="start", weight="bold"),
        text(162, 555, "bounded289 is compact but slower; localization abstains on the seven global conditions.", size=12, anchor="start"),
        text(72, 578, "Points are returned mean timings (no technical repeats); bars pool returned map availability by condition family.", size=11, anchor="start", fill="#52616f"),
        text(72, 597, "Maps/IoU were receipt-audited, not independently replayed from source pixels. Local blur is a surrogate, not lesion-removal ground truth.", size=11, anchor="start", fill="#52616f"),
        text(72, 622, "Validation/development evidence only; image resampling is not patient-level inference. The global-operation pooled value is 3,500 records per method.", size=11, anchor="start", fill="#52616f"),
        '</svg>',
    ]
    OUTPUT.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return OUTPUT


if __name__ == "__main__":
    print(build())
