#!/usr/bin/env python3
"""Copy paper figures from their generators and emit vector PDFs.

The capacity/latency figure is the SVG produced by
``scripts/build_track_a_conference_figure.py --source v2``. SVG is converted to
vector PDF with ``svglib``+``reportlab`` (pure Python, no system Cairo). If those
packages are absent the script refuses to fabricate a raster and says what to
install, because a rasterised chart would not be a 300-DPI vector deliverable.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "deliverables/track_a_capacity_latency_figure.svg"
DEST = ROOT / "paper/figures/capacity_latency.pdf"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true",
                        help="regenerate the SVG from the benchmark before converting")
    args = parser.parse_args()
    if args.rebuild or not SVG.is_file():
        subprocess.run([sys.executable, str(ROOT / "scripts/build_track_a_conference_figure.py"),
                        "--source", "v2"], check=True)
    DEST.parent.mkdir(parents=True, exist_ok=True)
    try:
        from reportlab.graphics import renderPDF
        from svglib.svglib import svg2rlg
    except ImportError:
        print("svglib and reportlab are required for vector PDF conversion:\n"
              "    python -m pip install svglib reportlab\n"
              "Refusing to substitute a raster figure.", file=sys.stderr)
        return 127
    drawing = svg2rlg(str(SVG))
    if drawing is None:
        print("svg2rlg could not parse the figure", file=sys.stderr)
        return 2
    renderPDF.drawToFile(drawing, str(DEST))
    print(f"{DEST} ({DEST.stat().st_size} bytes, vector)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
