# `paper/` — venue-agnostic LaTeX manuscript

Six content modules plus a supplement, sized so the core technical content lands
at 6–8 pages. The same sources compile for IEEE (6 pp), ACM (6–10 pp) or Springer
LNCS (8–10 pp) by swapping the class file in the preamble block of `main.tex`;
no prose is duplicated per venue.

```
paper/
  main.tex                 # preamble + \input of the modules; class switch lives here
  00_abstract.tex
  01_introduction.tex
  02_related_work.tex
  03_methods.tex
  04_results.tex
  05_limitations.tex
  06_conclusion.tex
  supplement.tex           # Track D stop-gate, per-operator tables, seeds, artifact hashes
  tables/                  # numbers copied from deliverables/*.csv (never hand-typed)
  references.bib
  build.sh                 # tries latexmk/pdflatex/tectonic; reports politely if absent
```

## Rules this manuscript follows

1. **No third-person auditor voice.** No "receipt-audited", no "the user reports",
   no unit-test counts in the title, abstract or main prose. One short
   *Provenance and reproducibility* paragraph states what was and was not rerun.
2. **Every number traces to a file.** Tables are generated from
   `deliverables/track_a_serialized_costs.csv`,
   `deliverables/track_a_returned_validation_summary.csv` and
   `deliverables/verification-evidence/bounded-acceleration-benchmark-v2.json`.
   `scripts/build_track_a_conference_tables.py` is the single generator; nothing is
   typed by hand.
3. **No claim-adjacent weasel words.** No "SOTA", "novel code", "clinical safety",
   "pixel-exact", "imperceptible", "robust to all transformations".
4. **Unmeasured cells say so.** `full16` and `full32` are labeled *wire-format
   only* until the v2 pixel run returns; the limitation section says this in one
   sentence rather than hiding it in a footnote.
5. **No venue dates.** No ISBI/other deadline is mentioned; the venue is chosen
   after the evidence is complete.

## Compiling

```sh
cd paper && ./build.sh main        # or: pdflatex main && bibtex main && pdflatex main
```

`build.sh` selects whichever of `latexmk`, `pdflatex` or `tectonic` is installed and
explains what to install otherwise. This environment has no TeX distribution, so
the sources are lint-checked (`python scripts/check_paper_sources.py`) rather than
compiled here; the check verifies structure, that every `\input` resolves, that
every `\cite` has a bibliography entry, and that the banned claim phrases are
absent.

## Double-blind preparation

`main.tex` compiles with `\usepackage[review]{anonymize}`-style blanking replaced
by the comment block marked `ANONYMIZE`. Swap in the venue's `anonymous` option and
uncomment the `\author{}` placeholder. No repository URL, no ORCID, no institution
name appears in the anonymized modules; the data-availability statement points to
the archived artifact set rather than a personal account.
