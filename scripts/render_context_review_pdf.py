#!/usr/bin/env python3
"""Render ``docs/PAPER_CONTEXT_REVIEW.md`` to a review-ready PDF.

No TeX engine exists in this environment and no PDF converter binary is installed,
so this goes Markdown -> HTML -> PDF through ``markdown`` and ``xhtml2pdf``, both
Python-only. The styled HTML output is written alongside the PDF because it is the
more faithful rendering if a reader prefers a browser.

Usage:
    .venv/bin/python scripts/render_context_review_pdf.py [--out DIR]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import markdown
from xhtml2pdf import pisa

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "PAPER_CONTEXT_REVIEW.md"

# The PDF renderer is confined to the workspace by its resource policy, so the font
# must live inside it. Matplotlib ships DejaVu, which covers every character used.
FONT_DIR = (Path(__file__).resolve().parents[1] / ".venv" / "lib" / "python3.11"
            / "site-packages" / "matplotlib" / "mpl-data" / "fonts" / "ttf")


def font_face() -> str:
    """Embed a font that actually covers the arrows, σ, ≤ and Δ this document uses.

    Without this xhtml2pdf falls back to Helvetica, which has no glyph for U+2192,
    U+2260 and friends, and those characters are silently dropped from the PDF.
    """
    faces = [
        ("DejaVuSans.ttf", "DejaVuSans", "normal"),
        ("DejaVuSans-Bold.ttf", "DejaVuSans", "bold"),
        ("DejaVuSans-Oblique.ttf", "DejaVuSans", "italic"),
        ("DejaVuSansMono.ttf", "DejaVuMono", "normal"),
        ("DejaVuSansMono-Bold.ttf", "DejaVuMono", "bold"),
    ]
    rules = []
    for filename, family, style in faces:
        path = FONT_DIR / filename
        if not path.is_file():
            continue
        rules.append(
            f"@font-face {{ font-family: '{family}'; src: url('{path.as_uri()}'); "
            f"font-weight: {style if style != 'italic' else 'normal'}; "
            f"font-style: {'italic' if style == 'italic' else 'normal'}; }}"
        )
    return "\n".join(rules)


CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
body { font-family: "DejaVuSans", Helvetica, sans-serif; font-size: 9pt;
       line-height: 1.45; color: #16181d; }
h1 { font-family: "DejaVuSans", Helvetica, sans-serif; font-size: 17pt;
     color: #0b2545; margin: 0 0 10pt 0; line-height: 1.25; }
h2 { font-family: "DejaVuSans", Helvetica, sans-serif; font-size: 12.5pt;
     color: #0b2545; margin: 16pt 0 6pt 0;
     border-bottom: 1px solid #c8d3e0; padding-bottom: 3pt; }
h3 { font-family: "DejaVuSans", Helvetica, sans-serif; font-size: 10.5pt;
     color: #1b3a5c; margin: 12pt 0 4pt 0; }
p { margin: 0 0 6pt 0; }
ul, ol { margin: 0 0 6pt 0; padding-left: 16pt; }
li { margin-bottom: 2.5pt; }
table { border-collapse: collapse; width: 100%; margin: 7pt 0 10pt 0;
        font-size: 7.6pt; }
th { background: #0b2545; color: #ffffff; text-align: left;
     padding: 3.5pt 4pt; font-weight: bold; }
th code { background: transparent; color: #ffffff; }
td { padding: 3pt 4pt; border-bottom: 0.5px solid #dde4ec; vertical-align: top; }
code { font-family: "DejaVuMono", monospace; font-size: 7.5pt;
       background: #eef2f7; color: #0b2545; }
pre { background: #f5f8fb; border-left: 2.5pt solid #4a7fb5; padding: 6pt 8pt;
      font-family: "DejaVuMono", monospace; font-size: 7.2pt;
      margin: 6pt 0 10pt 0; }
pre code { background: transparent; font-size: 7.2pt; }
blockquote { border-left: 2.5pt solid #c8d3e0; margin: 0 0 6pt 0;
             padding-left: 8pt; color: #4a5563; }
strong { color: #0b2545; }
hr { border: none; border-top: 1px solid #c8d3e0; margin: 12pt 0; }
a { color: #1a5fa8; text-decoration: none; }
"""


CELL = re.compile(r"<(t[hd])[^>]*>(.*?)</\1>", re.S)
ROW = re.compile(r"<tr>(.*?)</tr>", re.S)
TAG = re.compile(r"<[^>]+>")
TABLE = re.compile(r"<table>(.*?)</table>", re.S)


def _column_widths(rows: list[list[str]]) -> list[int]:
    """Split 100 % of the table width by how much text each column carries.

    xhtml2pdf distributes table width evenly when it has no guidance, which gives a
    column of bare numbers the same share as a column of prose. Weighting by the
    square root of the longest cell keeps short columns short without letting one
    long cell starve the rest.
    """
    columns = max(len(row) for row in rows)
    weights = []
    for index in range(columns):
        longest = max((len(row[index]) for row in rows if index < len(row)), default=1)
        weights.append(max(longest, 4) ** 0.5)
    total = sum(weights)
    raw = [100.0 * weight / total for weight in weights]
    # Leave a floor so no column is crushed, then renormalise.
    floor = 7.0
    raw = [max(value, floor) for value in raw]
    scale = 100.0 / sum(raw)
    return [max(1, round(value * scale)) for value in raw]


def add_colgroups(html: str) -> str:
    """Give every table explicit per-cell widths so the renderer honours them.

    xhtml2pdf ignores ``<colgroup>`` and distributes table width evenly when it has
    no other guidance, which hands a column of bare numbers the same share as a
    column of prose. Widths must be repeated on each cell; putting them only on the
    header row lets the body rows recompute their own geometry, which crushes the
    first column and drops glyphs outside the header cell.
    """

    def fix(match: re.Match[str]) -> str:
        inner = match.group(1)
        rows = []
        for row in ROW.findall(inner):
            cells = [TAG.sub("", cell).strip() for _, cell in CELL.findall(row)]
            if cells:
                rows.append(cells)
        if not rows:
            return match.group(0)
        widths = _column_widths(rows)
        counter = {"index": 0}

        def style_cell(cell: re.Match[str]) -> str:
            tag, body = cell.group(1), cell.group(2)
            position = counter["index"] % len(widths)
            counter["index"] += 1
            extra = "background-color:#0b2545;" if tag == "th" else ""
            return (f'<{tag} style="width:{widths[position]}%;{extra}">'
                    f"{body}</{tag}>")

        # Walk rows in document order so the column counter stays aligned.
        def fix_row(row: re.Match[str]) -> str:
            counter["index"] = 0
            return f"<tr>{CELL.sub(style_cell, row.group(1))}</tr>"

        return f"<table>{ROW.sub(fix_row, inner)}</table>"

    return TABLE.sub(fix, html)


HEADER = re.compile(r"<th([^>]*)>(.*?)</th>", re.S)
CODE = re.compile(r"<code>(.*?)</code>", re.S)


def unwrap_header_code(html: str) -> str:
    """Replace ``<code>`` inside a header cell with plain text.

    xhtml2pdf draws a filled rectangle for an inline code span on the dark header
    background, which hides the glyph behind it. Header cells are short labels, so
    losing the monospace styling there costs nothing.
    """
    def fix(match: re.Match[str]) -> str:
        # Python 3.11 forbids a backslash inside an f-string expression, so the
        # unwrapped cell body is built first.
        body = CODE.sub(r"\1", match.group(2))
        return "<th" + match.group(1) + ">" + body + "</th>"

    return HEADER.sub(fix, html)


def render(out_dir: Path) -> tuple[Path, Path]:
    text = SOURCE.read_text(encoding="utf-8")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    body = add_colgroups(body)
    body = unwrap_header_code(body)
    html = (
        "<!DOCTYPE html>\n<html><head><meta charset='utf-8'>"
        "<title>Paper context review</title>"
        f"<style>{font_face()}\n{CSS}</style></head><body>{body}</body></html>"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / "PAPER_CONTEXT_REVIEW.html"
    pdf_path = out_dir / "PAPER_CONTEXT_REVIEW.pdf"
    html_path.write_text(html, encoding="utf-8")
    with pdf_path.open("wb") as handle:
        status = pisa.CreatePDF(html, dest=handle, encoding="utf-8")
    if status.err:
        raise RuntimeError(f"xhtml2pdf reported {status.err} error(s)")
    return pdf_path, html_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "deliverables" / "review"),
                        help="output directory (default: deliverables/review)")
    args = parser.parse_args()
    pdf, html = render(Path(args.out))
    print(f"{pdf.relative_to(ROOT)}  {pdf.stat().st_size:,} B")
    print(f"{html.relative_to(ROOT)}  {html.stat().st_size:,} B")
    return 0


if __name__ == "__main__":
    sys.exit(main())
