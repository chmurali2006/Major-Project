# Disclosure statement (AI assistance)

Several venues now require an explicit statement about generative-AI assistance in
the *writing and engineering* process (as distinct from AI methods used as the
object of study). This file holds the text to paste into the submission system, plus
the exact facts a reviewer or editor would need to check it.

## Short form (fits an "AI-use" field, ~60 words)

> An AI coding agent was used to assist with repository engineering: refactoring
> runners, writing unit tests, generating tables and figures from committed
> artifacts, and copy-editing the manuscript. All numerical results were produced by
> the committed scripts, and every claim was checked against those artifacts by the
> authors, who take full responsibility for the content.

## Long form (if the venue asks for detail)

> **What was assisted.** An agent working inside the repository: source refactoring,
> test construction, the release-hygiene gate, the LaTeX table and figure
> generators, the guarded validation runner, and language editing.
>
> **What was not.** No result in this paper was produced by a language model. Every
> number is emitted by one of the commands listed in
> `docs/ARTIFACT_EVALUATION.md` from committed JSON/CSV artifacts, and
> `scripts/check_paper_sources.py` fails the build if prose numbers disagree with
> those artifacts. No synthetic data were generated to stand in for measurements.
> No image was generated or altered for any figure: all figures are vector plots of
> committed numeric results.
>
> **Human responsibility.** The authors verified every claim against the artifact,
> decided the scope (including what *not* to claim), and accept responsibility for
> the content, per the venue's policy on author accountability.

## Facts an editor may want to verify

| Check | Command | Expected |
|---|---|---|
| Prose numbers match artifacts | `python scripts/check_paper_sources.py` | `status: pass` |
| Tables regenerate byte-identically | `python scripts/run_conference_gates.py` | `tables-fresh: pass` |
| No fabricated evidence artifacts | `python scripts/check_release_hygiene.py` | exit 0 |
| Benchmark parity is 0-bit | `python scripts/benchmark_bounded_acceleration.py` | 0/18, 0/180, 0/180 |

## Anonymisation (double-blind venues)

`paper/main.tex` is the only file that carries author metadata, and it currently
ships the placeholder block

```latex
\author[1]{Author One}
\affil[1]{Affiliation withheld for double-blind review}
```

so the repository is already in a submittable double-blind state. To de-anonymise
for a camera-ready, replace those two lines and nothing else; the numbered modules
are checked for leaked identity:

```sh
python scripts/check_paper_sources.py   # includes check_anonymity()
```

`check_anonymity()` scans the numbered modules and the supplement for a repository
URL, an institution string, an e-mail address, an acknowledgment section, and any
funding statement, and fails the build if one appears. The supplement's
"availability" sentence is written to survive anonymisation: it describes the
artifact rather than linking to it.
