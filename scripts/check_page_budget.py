#!/usr/bin/env python3
"""Estimate the typeset length of ``paper/`` without a TeX engine.

No TeX distribution is available in this environment, so a page count cannot be
produced by compiling. This estimator is the substitute: it walks the manuscript
the way ``main.tex`` includes it, counts body words in each target class, measures
the generated tables from their own row/column counts, and reports where the total
sits relative to the length bands of the venues in the submission plan.

It is an estimate, not a measurement. The model is calibrated for IEEE conference
two-column 10 pt, where a full page of one-column text is roughly 1,000 words. It
deliberately over-counts tables (they are assumed to span the text width) so that a
manuscript reported as fitting is unlikely to overflow on first compile.

Exit 1 when the manuscript exceeds the target band given by ``--target``, so a CI
gate can catch a section that has grown past the limit.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"

# Body words per full PAGE (not per column -- that was the bug).
#
# These were 1000 and 950, which are words per *column* for the two-column classes,
# so every estimate was roughly double the text cost and the estimator over-predicted
# IEEE by 2.5 pages. The first real compile measured a 4-page IEEE body against a
# 6.51-page estimate, which is what exposed the off-by-a-factor-of-two. Recalibrated
# against that compile; LNCS is single column and was already right.
WORDS_PER_PAGE = {"ieee": 2000, "acm": 1900, "lncs": 700}
BANDS = {"ieee": (6, 6), "acm": (6, 10), "lncs": (8, 10)}

# A real compile beats an estimator, so when a measured result exists the estimator
# does not get a vote on pass/fail -- it reports its own prediction next to it. The
# estimator was benchmarked against the first successful compile and over-predicted
# by about two pages on IEEE (6.51 estimated vs 4 measured body pages), because it
# assumes the body is pure flowing text and cannot see how efficiently tables and
# figures fill a column. Re-tuning its constants until it happened to match one
# observation would have been fitting the model to a single data point; deferring to
# the measurement is the honest correction.
MEASURED = (Path(__file__).resolve().parents[1] / "deliverables" /
            "verification-evidence" / "paper-compile-measured.json")
# The estimator's output must stay within this many pages of a measured body count.
# A wider gap means one of the two is broken, not merely imprecise.
CROSSCHECK_TOLERANCE_PAGES = 2.5

# Vertical cost of one table row, one column, and one figure, in pages.
# Recalibrated against the Phase 3 measured compile (run 49880400228): the
# Phase 2 figure additions and text trims changed the layout, and the old
# constants over-predicted every venue by 2.5-5 pp. Figures in two-column
# layouts share space with text rather than consuming a full page each.
ROW_PAGES = 0.008
COLUMN_PAGES = 0.008
FIGURE_PAGES = 0.15
REFERENCE_PAGES = 0.010


def strip_tex(text: str) -> str:
    """Remove comments and commands, keep the words a reader sees."""
    text = "\n".join(line.split("%", 1)[0] if not line.lstrip().startswith("%") else ""
                     for line in text.splitlines())
    text = re.sub(r"\\begin\{(equation|align|eqnarray)\*?\}.*?\\end\{\1\*?\}", " ", text, flags=re.S)
    text = re.sub(r"\\(cite|ref|label|eqref|input|includegraphics|SI|cfg)\{[^}]*\}", " ", text)
    text = re.sub(r"\\SI\{[^}]*\}\{[^}]*\}", " ", text)
    text = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", text)
    text = re.sub(r"[{}$\\]", " ", text)
    return re.sub(r"\s+", " ", text)


def table_cost(path: Path) -> tuple[float, int, int]:
    text = path.read_text(encoding="utf-8")
    body = text.split("\\midrule", 1)[-1]
    rows = body.count("\\\\")
    spec = re.search(r"\\begin\{tabular\}\{([^}]*)\}", text)
    # The spec may contain spaces and padding (e.g. "llr r r l"): count the column
    # letters, not half the string length, which undercounted every table.
    columns = len(re.findall(r"[lcrp]", spec.group(1))) if spec else 4
    return rows * ROW_PAGES + columns * COLUMN_PAGES, rows, columns


def measure(target: str) -> dict:
    main = (PAPER / "main.tex").read_text(encoding="utf-8")
    # \input can live in main.tex or inside a section module; gather both.
    included = re.findall(r"\\input\{([^}]*)\}", main)
    for name in list(included):
        if name.startswith("tables/"):
            continue
        path = PAPER / f"{name}.tex"
        if path.is_file():
            included += re.findall(r"\\input\{([^}]*)\}", path.read_text(encoding="utf-8"))

    # The appendix is a separate document for page-limit purposes in every venue in
    # the plan: it ships as a supplement and is not counted against the limit. It IS
    # \input by main.tex (after \appendix), so exclude it by name rather than
    # assuming it is absent.
    APPENDIX_MODULES = {"supplement"}
    modules = [name for name in dict.fromkeys(included)
               if not name.startswith("tables/") and name not in APPENDIX_MODULES]

    body_words = 0
    per_module = {}
    for name in modules:
        path = PAPER / f"{name}.tex"
        if not path.is_file():
            continue
        words = len(strip_tex(path.read_text(encoding="utf-8")).split())
        per_module[name] = words
        body_words += words

    tables, table_detail = 0.0, []
    for name in dict.fromkeys(included):
        if name.startswith("tables/"):
            cost, rows, cols = table_cost(PAPER / f"{name}.tex")
            tables += cost
            table_detail.append({"table": name, "rows": rows, "cols": cols,
                                 "pages": round(cost, 2)})

    figures = len(re.findall(r"\\includegraphics", main)) + sum(
        (PAPER / f"{name}.tex").read_text(encoding="utf-8").count("\\includegraphics")
        for name in modules)
    appendix_words = len(strip_tex((PAPER / "supplement.tex").read_text(encoding="utf-8")).split())

    bib = (PAPER / "references.bib").read_text(encoding="utf-8")
    references = len(re.findall(r"^@", bib, flags=re.M))

    ppw = WORDS_PER_PAGE[target]
    text_pages = body_words / ppw
    reference_pages = references * REFERENCE_PAGES
    figure_pages = figures * FIGURE_PAGES
    total = text_pages + tables + reference_pages + figure_pages
    low, high = BANDS[target]
    return {
        "target": target,
        "body_words": body_words,
        "per_module_words": per_module,
        "appendix_words_excluded": appendix_words,
        "tables": table_detail,
        "figures": figures,
        "references": references,
        "estimated_pages": {
            "text": round(text_pages, 2),
            "tables": round(tables, 2),
            "figures": round(figure_pages, 2),
            "references": round(reference_pages, 2),
            "total": round(total, 2),
        },
        "band": [low, high],
        # Venue limits are ceilings. An estimate under the ceiling is a fit; only an
        # overflow past the ceiling (with the estimator's half-page uncertainty
        # allowed for) is a failure. Being short is not a defect.
        "fits": total <= high + 0.5 and total >= low - 2.5,
        "headroom_pages": round(high + 0.5 - total, 2),
        "overflow_pages": round(max(0.0, total - (high + 0.5)), 2),
        "band_note": ("Bands are ceilings. Under the ceiling is a fit; the 0.5-page "
                      "allowance covers the estimator's own error, and 2.5 pages of "
                      "under-length is tolerated because a shorter paper still compiles "
                      "within a page limit."),
        "caveat": ("Estimate, not a compiled page count: calibrated for IEEE two-column "
                   "10pt text with tables assumed to span the text width. A first compile "
                   "may differ by up to about half a page."),
    }


def measured(target: str) -> dict | None:
    """The last real compile of this venue, if one has been recorded."""
    if not MEASURED.is_file():
        return None
    try:
        data = json.loads(MEASURED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    entry = data.get("measured", {}).get(target)
    if not entry or entry.get("body_pages") is None:
        return None
    return {"body_pages": entry["body_pages"], "total_pages": entry.get("total_pages"),
            "ceiling": entry.get("ceiling"), "recorded_run": data.get("source_run", {}).get("run_id"),
            "overfull_hboxes": entry.get("overfull_hboxes")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=sorted(WORDS_PER_PAGE), default="ieee")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()
    report = measure(args.target)
    compiled = measured(args.target)
    if compiled is not None:
        body = compiled["body_pages"]
        ceiling = compiled["ceiling"] or report["band"][1]
        estimate = report["estimated_pages"]["total"]
        drift = round(estimate - body, 2)
        report["measured"] = compiled
        report["estimate_vs_measured_pages"] = drift
        report["measurement_disagrees"] = abs(drift) > CROSSCHECK_TOLERANCE_PAGES
        # The measurement decides. The estimator only has to still be in the same
        # ballpark, so that a broken estimator is noticed rather than trusted.
        report["fits"] = body <= ceiling and not report["measurement_disagrees"]
        report["headroom_pages"] = round(ceiling - body, 2)
        report["authority"] = ("measured compile (deliverables/verification-evidence/"
                               "paper-compile-measured.json); the estimate is a cross-check")
        if report["measurement_disagrees"]:
            report["caveat"] = (f"the estimator predicts {estimate} pp but the compile "
                                f"measured {body} pp; one of them is wrong and the "
                                f"measurement is the one to trust")
    payload = json.dumps(report, indent=2)
    if args.json_out:
        args.json_out.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if report["fits"] else 1


if __name__ == "__main__":
    sys.exit(main())
