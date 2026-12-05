#!/usr/bin/env bash
# Compile the manuscript, or explain what to install. No TeX distribution ships
# with this repository; `python scripts/check_paper_sources.py` is the CI stand-in.
set -euo pipefail
cd "$(dirname "$0")"
name="${1:-main}"
if command -v latexmk >/dev/null 2>&1; then
  latexmk -pdf -interaction=nonstopmode -halt-on-error "${name}.tex"
elif command -v pdflatex >/dev/null 2>&1; then
  pdflatex -interaction=nonstopmode -halt-on-error "${name}.tex"
  if command -v bibtex >/dev/null 2>&1; then bibtex "${name}" || true; fi
  pdflatex -interaction=nonstopmode -halt-on-error "${name}.tex"
  pdflatex -interaction=nonstopmode -halt-on-error "${name}.tex"
elif command -v tectonic >/dev/null 2>&1; then
  tectonic "${name}.tex"
else
  cat >&2 <<'MSG'
No LaTeX engine found (looked for latexmk, pdflatex, tectonic).
Install a TeX distribution (TeX Live / MiKTeX / tectonic) and rerun.

Meanwhile, the sources are structurally checked by:
    python scripts/check_paper_sources.py
which verifies that every \input resolves, every \cite has a .bib entry, the
section modules are present, and none of the banned claim phrases appear.
MSG
  exit 127
fi
