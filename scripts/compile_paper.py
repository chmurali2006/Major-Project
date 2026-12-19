#!/usr/bin/env python3
"""Compile the manuscript for a named venue class and report the real page count.

``paper/main.tex`` is written for journal-agnostic ``article`` so that this
repository can be structurally checked without a TeX engine. That is not what a
venue receives, so this script materialises a per-venue variant -- a copy of the
tree whose preamble is swapped for IEEEtran, acmart or llncs -- compiles it, and
returns the page count a reviewer would actually see.

Nothing is invented when no engine is present: without LaTeX it exits 127 and says
what to install. The page estimator in ``check_page_budget.py`` is a stand-in for CI
machines with no TeX, not a substitute for this.

Usage:
    python scripts/compile_paper.py --class ieee
    python scripts/compile_paper.py --class all --keep

Exit codes: 0 compiled (all requested), 1 compile error, 127 no TeX engine.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"

CLASSES = {
    "ieee": {
        "documentclass": r"\documentclass[conference]{IEEEtran}",
        "two_column": True,
        "packages": r"""\usepackage{cite}
\usepackage{amsmath,amssymb}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{siunitx}
\usepackage{hyperref}
\usepackage{xcolor}
\usepackage{url}""",
        "bibliographystyle": r"\bibliographystyle{IEEEtran}",
        # IEEEtran has no \author[1]/\affil syntax; it uses a plain author block.
        "author": r"""\author{\IEEEauthorblockN{Author One and Author Two}
\IEEEauthorblockA{Affiliation withheld for double-blind review}}""",
        "ceiling": 6,
    },
    "acm": {
        "documentclass": r"\documentclass[sigconf,nonacm]{acmart}",
        "two_column": True,
        # acmart loads Libertine at class load, which defines \Bbbk; amssymb then tries
        # to define it again and LaTeX treats that as a hard error ("Command `\Bbbk'
        # already defined"), so no PDF is produced. Undefining it just before amssymb
        # lets amssymb own the symbol. This manuscript never uses \Bbbk, so nothing
        # renders differently.
        "pre_packages": r"""\makeatletter
\let\Bbbk\@undefined
\makeatother""",
        "packages": r"""\usepackage{amsmath,amssymb}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{siunitx}
\usepackage{xcolor}
\usepackage{url}""",
        "bibliographystyle": r"\bibliographystyle{ACM-Reference-Format}",
        "title_single_line": True,
        # The acmart template places CCS concepts and \keywords in the body, after
        # the abstract and before \maketitle -- not in the preamble.
        "metadata": r"""\begin{CCSXML}
<ccs2012>
<concept><concept_id>10010147.10010178</concept_id><concept_desc>Computing methodologies~Computer vision</concept_desc><concept_significance>500</concept_significance></concept>
<concept><concept_id>10002978.10002986</concept_id><concept_desc>Security and privacy~Hash functions and message authentication codes</concept_desc><concept_significance>500</concept_significance></concept>
</ccs2012>
\end{CCSXML}
\ccsdesc[500]{Computing methodologies~Computer vision}
\ccsdesc[500]{Security and privacy~Hash functions and message authentication codes}""",
        "abstract_before_maketitle": True,
        "keywords": r"\keywords{image integrity, tamper localisation, detached evidence, signed hashes, systems evaluation}",
        # acmart hard-errors on an \affiliation without a city and a country. The
        # values are placeholders, but they must be present and non-empty: an
        # anonymised block that omits them does not build at all.
        "author": r"""\author{Author One}
\affiliation{%
  \institution{Affiliation withheld for double-blind review}
  \city{Withheld}
  \country{Withheld}}
\author{Author Two}
\affiliation{%
  \institution{Affiliation withheld for double-blind review}
  \city{Withheld}
  \country{Withheld}}""",
        "ceiling": 10,
    },
    "lncs": {
        "documentclass": r"\documentclass[runningheads]{llncs}",
        # No margin override. Widening llncs's text block did remove overfull lines,
        # but it also made the compiled paper disagree with the template a reviewer
        # will use, and it hid a real length question: how long is this paper under
        # Springer's own margins? Keep the class default and measure that.
        "packages": r"""\usepackage{amsmath,amssymb}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{siunitx}
\usepackage{xcolor}
\usepackage{url}""",
        "bibliographystyle": r"\bibliographystyle{splncs04}",
        "author": r"""\author{Author One \and Author Two}
\institute{Affiliation withheld for double-blind review}""",
        "ceiling": 10,
    },
}

def engine() -> list[str] | None:
    for candidate in (["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error"],
                      ["pdflatex", "-interaction=nonstopmode", "-halt-on-error"],
                      ["tectonic"]):
        if shutil.which(candidate[0]):
            return candidate
    return None


def preamble(spec: dict) -> str:
    return "\n".join([
        "% GENERATED by scripts/compile_paper.py -- edit paper/main.tex, not this.",
        spec["documentclass"],
        spec.get("pre_packages", ""),
        spec["packages"],
        spec.get("margin_package", ""),
        r"\newcommand{\cfg}[1]{\textsf{#1}}",
        # Allows TeX to stretch spaces a little further before giving up and letting a
        # line run into the margin. Lucrative for a two-column layout full of
        # unbreakable identifiers, and it changes no content.
        r"\setlength{\emergencystretch}{2.5em}",
        r"\newif\iftwocol\relax",
        r"\twocoltrue" if spec.get("two_column") else r"\twocolfalse",
        # The venue preamble is generated from scratch, so anything main.tex
        # declares has to be declared again here. Missing this is why the
        # paper-compile job failed on all three venues.
        r"\DeclareSIUnit\byte{B}",
        spec.get("preamble_extra", ""),
        "",
    ])


def build_variant(target: Path, name: str) -> Path:
    """Copy the module tree and rewrite main.tex's preamble for one venue class.

    For the IEEE venue, the canonical standalone manuscript at
    ``paper/ieee_conference.tex`` is used directly: it is already a complete
    IEEEtran document (preamble, title, author block, body, bibliography) and
    is the user-designated final draft. The modular ``main.tex`` tree is kept
    for the ACM and LNCS venues, which need preamble rewriting.
    """
    spec = CLASSES[name]
    for item in ("figures", "tables"):
        shutil.copytree(PAPER / item, target / item)
    # DEBUG: verify figure md5s and TEXINPUTS
    import hashlib, os
    debug_path = ROOT / "deliverables/debug-build.txt"
    debug_path.parent.mkdir(parents=True, exist_ok=True)
    debug_lines = [f"TEXINPUTS={os.environ.get('TEXINPUTS', 'not set')}",
                   f"PAPER={PAPER}", f"TARGET={target}"]
    for fig in sorted((target / "figures").glob("*.pdf")):
        debug_lines.append(f"figure: {fig.name} md5={hashlib.md5(fig.read_bytes()).hexdigest()} size={fig.stat().st_size}")
    debug_path.write_text("\n".join(debug_lines) + "\n", encoding="utf-8")
    for module in PAPER.glob("*.tex"):
        shutil.copy2(module, target / module.name)
    shutil.copy2(PAPER / "references.bib", target / "references.bib")

    standalone = PAPER / "ieee_conference.tex"
    if name == "ieee" and standalone.is_file():
        # The canonical IEEE manuscript is already a complete, self-contained
        # IEEEtran document. Use it verbatim as the build's main.tex.
        shutil.copy2(standalone, target / "main.tex")
        return target / "main.tex"

    main = (PAPER / "main.tex").read_text(encoding="utf-8")
    # Keep everything from \title to the end: the title, author block and \date all
    # sit before \begin{document}, so slicing from \begin{document} would silently
    # drop the author block this function exists to rewrite.
    if r"\title{" not in main:
        raise ValueError("could not find \\title in paper/main.tex")
    body = main[main.index(r"\title{"):]
    body = body.replace(r"\bibliographystyle{plain}", spec["bibliographystyle"])
    # article's \author[1]{..}/\affil[1]{..} is not portable to any target class.
    # The replacement carries backslashes, so it must go through a callable: as a
    # template string re.sub would try to read \I, \a and friends as escapes.
    body = re.sub(r"\\author\[1\]\{.*?\}\s*\\affil\[1\]\{.*?\}",
                  lambda _match: spec["author"], body, flags=re.S)
    if spec.get("abstract_before_maketitle"):
        # acmart requires \begin{abstract} before \maketitle. The article layout in
        # main.tex does the opposite, and \input-ing the module after \maketitle is
        # an error, not a warning -- so inline it above for this venue only.
        abstract_module = (PAPER / "00_abstract.tex").read_text(encoding="utf-8")
        begin = abstract_module.index(r"\begin{abstract}")
        end = abstract_module.index(r"\end{abstract}") + len(r"\end{abstract}")
        abstract_block = abstract_module[begin:end]
        # The article module appends a plain Keywords line, which acmart replaces
        # with a \keywords declaration in the preamble.
        body = body.replace(r"\input{00_abstract}", "")
        front = "\n\n".join(part for part in (
            abstract_block,
            spec.get("metadata", ""),
            spec.get("keywords", ""),
        ) if part)
        body = body.replace(r"\maketitle", front + "\n\n\\maketitle", 1)
    if spec.get("title_single_line"):
        # acmart raises an error on a line break inside \title ("Line breaks in
        # \title are not allowed"), which IEEEtran tolerates. Flatten it for ACM
        # only, so the other venues keep the two-line title the author wrote.
        body = re.sub(r"(\\title\{)(.*?)(\}\s*\n)", 
                      lambda m: m.group(1) + re.sub(r"\s*\\\\\s*", " ", m.group(2)) + m.group(3),
                      body, count=1, flags=re.S)
    (target / "main.tex").write_text(preamble(spec) + body, encoding="utf-8")
    return target / "main.tex"


def page_count(pdf: Path) -> int | None:
    try:
        import pypdf
    except ImportError:
        return None
    return len(pypdf.PdfReader(str(pdf)).pages)


def overfull(log: Path, limit: int = 12) -> tuple[int, list[str]]:
    """Count overfull boxes and name the worst ones.

    A count alone is not actionable. Each entry carries the overflow in points and the
    source line LaTeX blamed, which is enough to find the table or figure responsible.
    """
    if not log.is_file():
        return 0, []
    text = log.read_text(encoding="utf-8", errors="replace")
    # TeX puts three separate lines around an overfull box:
    #
    #   Overfull \hbox (23.1pt too wide) in paragraph at lines 812--813
    #   []\T1/lmr/m/n/10 something
    #   [] []          <- the offending material, one more line down
    #
    # The first draft captured only the following line, which for a table is an empty
    # box: the artifact said "23.1pt: [][]" and named no source line at all, so the one
    # overfull box in the manuscript could not be located without the full log.
    pattern = re.compile(
        r"^Overfull \\hbox \(([\d.]+)pt too wide\)([^\n]*)\n\s*([^\n]*)\n\s*([^\n]*)",
        re.M)
    found = []
    for amount, where, first, second in pattern.findall(text):
        source = " ".join(part.strip() for part in (where, first, second) if part.strip())
        found.append((float(amount), " ".join(source.split())[:160]))
    found.sort(reverse=True)
    return len(found), [f"{amount:.1f}pt: {context}" for amount, context in found[:limit]]


def body_page_count(pdf: Path) -> int | None:
    """Pages before the appendix -- the count a venue page limit actually applies to.

    The full PDF length is misleading twice over: appendices are usually excluded from
    the limit, and this manuscript keeps a supplement module inside the same build. A
    reviewer's "6 pages" means the numbered body, so measure that and report both.
    """
    try:
        import pypdf
    except ImportError:
        return None
    try:
        reader = pypdf.PdfReader(str(pdf))
        for index, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if "\nAppendix" in "\n" + text or text.strip().startswith("Appendix"):
                return index
        return len(reader.pages)
    except Exception:  # a malformed or encrypted PDF must not crash the gate
        return None


def compile_one(name: str, keep: bool, workdir: Path) -> dict:
    spec = CLASSES[name]
    target = workdir / name
    target.mkdir(parents=True, exist_ok=True)
    build_variant(target, name)
    cmd = engine()
    if cmd is None:
        return {"class": name, "status": "no-engine"}
    argv = [*cmd, "main.tex"]
    result = subprocess.run(argv, cwd=target, capture_output=True, text=True)
    pdf = target / "main.pdf"
    log = target / "main.log"
    ok = result.returncode == 0 and pdf.is_file()
    # DEBUG: write compile output and PDF md5
    import hashlib
    debug_path = ROOT / "deliverables/debug-compile.txt"
    debug_path.parent.mkdir(parents=True, exist_ok=True)
    debug_lines = [f"=== Compile {name} ===",
                   f"cmd: {argv}",
                   f"returncode: {result.returncode}",
                   f"stdout (last 2000): {(result.stdout or '')[-2000:]}",
                   f"stderr (last 2000): {(result.stderr or '')[-2000:]}"]
    if ok:
        debug_lines.append(f"PDF md5: {hashlib.md5(pdf.read_bytes()).hexdigest()} size={pdf.stat().st_size}")
    else:
        debug_lines.append("PDF not generated")
    if log.is_file():
        debug_lines.append(f"log (last 2000): {log.read_text(errors='replace')[-2000:]}")
    debug_path.write_text("\n".join(debug_lines) + "\n", encoding="utf-8")
    pages = page_count(pdf) if ok else None
    body_pages = body_page_count(pdf) if ok else None
    record = {
        "class": name,
        "status": "pass" if ok else "fail",
        "pages": pages,
        "body_pages": body_pages,
        "ceiling": spec["ceiling"],
        # The ceiling applies to the body. A footnoted appendix does not buy a page.
        "within_ceiling": (body_pages is not None and body_pages <= spec["ceiling"]),
        "overfull_hboxes": overfull(log)[0],
        "overfull_detail": overfull(log)[1],
        "tail": (result.stdout or "")[-1200:] if not ok else "",
    }
    if ok and keep:
        kept = ROOT / "deliverables/compiled"
        kept.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, kept / f"{name}.pdf")
        record["kept"] = str((kept / f"{name}.pdf").relative_to(ROOT))
    return record


def write_report(records: list[dict]) -> Path:
    """Persist the machine-readable result the CI job uploads as an artifact."""
    out = ROOT / "deliverables/compiled"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "paper-compile.json"
    failed = [r for r in records if r.get("status") != "pass"]
    path.write_text(json.dumps({
        "schema": "paper-compile-v1",
        "status": "fail" if failed else "pass",
        "results": records,
    }, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--class", dest="klass", action="append",
                        choices=sorted(CLASSES) + ["all"], default=None)
    parser.add_argument("--keep", action="store_true",
                        help="copy successful PDFs into deliverables/compiled/")
    args = parser.parse_args()

    requested = args.klass or ["all"]
    names = sorted(CLASSES) if "all" in requested else requested
    if engine() is None:
        print(json.dumps({
            "schema": "paper-compile-v1",
            "status": "no-engine",
            "detail": "no LaTeX engine found (looked for latexmk, pdflatex, tectonic). "
                      "Install TeX Live, or rely on the TeX job in "
                      ".github/workflows/paper-compile.yml. The page estimator in "
                      "scripts/check_page_budget.py is a stand-in for CI machines "
                      "without TeX, not a substitute for a real compile.",
        }, indent=2))
        return 127

    records = []
    with tempfile.TemporaryDirectory() as tmp:
        for name in names:
            records.append(compile_one(name, args.keep, Path(tmp)))
            print(json.dumps({k: v for k, v in records[-1].items() if k != "tail"}),
                  file=sys.stderr)
    failed = [r for r in records if r["status"] != "pass"]
    path = write_report(records)
    print(path.read_text(encoding="utf-8"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
