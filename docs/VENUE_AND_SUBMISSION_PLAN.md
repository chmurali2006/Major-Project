# Venue selection and submission plan

**Purpose.** The paper is deliberately venue-agnostic: one source tree compiles to a
real PDF under IEEEtran, acmart and llncs. Measured in CI, not estimated:
**IEEE body 4 pp** (ceiling 6), **ACM body 3 pp** (ceiling 10), **LNCS body 9 pp**
(ceiling 10), all with zero pages of overflow. This document records *which* venue we
will aim at, *what evidence* each venue demands, and *what is still missing*. It
supersedes the retired ISBI 2027 draft in `docs/ARCHIVE/`.

**Deadlines are not quoted here.** They move, and a stale date in a repository is
worse than no date. Confirm the current deadline on the venue's own call-for-papers
page before planning around it.

---

## 1. The honest evidence ledger

Everything below is what the repository can *currently* defend.

| Claim | Status | Where it lives |
|---|---|---|
| Exact serialized-byte accounting for 8 configurations at 512×512, verified against the implementation by a unit test | **measured (closed form)** | `deliverables/track_a_serialized_costs.csv`, `paper/tables/bytes.tex` |
| Fine-map coverage and IoU on the 500-image validation split for `full4`, `full8`, `full16`, `full32`, `bounded289` | **executed by us from source pixels (v2), 25,000 rows, 0 invariant violations** | `deliverables/track_a_returned_validation_summary.csv` |
| `bounded289` abstains on all 3,500 global-operation records while complete digests return maps | **measured** | `paper/tables/coverage.tex` |
| Sharp capacity phase transition at `k = t + 1` for `t ∈ {8, 64, 289}` | **measured, synthetic seeded RGB** | `deliverables/verification-evidence/bounded-acceleration-benchmark-v2.json` |
| Compiled locator: 5.3× at the radius boundary, 3.2× at `k=64`, 0-bit packet/verdict/map parity | **measured, synthetic seeded RGB, one CPU** | same |
| `full16` / `full32` behaviour | **measured** — and they lose far more localisation than their byte saving suggests | `paper/tables/coverage.tex` |
| Signed Merkle comparator | **measured** — 122 B sidecar + 482 B/tile; crosses `bounded289` at k=39 | `deliverables/verification-evidence/merkle-comparator-v1.json`, `paper/tables/merkle.tex` |
| Multi-scale edit battery (6 conditions) | **implemented and unit-tested, not executed** | `src/multiscale_edits.py`, `scripts/experiment_multiscale_edits_v3.py` |
| Neural baselines (EditGuard, OmniGuard) | **not run; upstream licence absent**. The MIT-licensed Meta FAIR WAM checkpoint is the legally clean alternative and is the next comparator to acquire | `deliverables/LICENSE_COMPLIANCE.md` |
| External cohort (SIIM-ISIC 2020) | **not run; gated on owner authorization** | `docs/PHASE_C_AUTHORIZATION_GATE.md` |

### Why that is enough for *some* venues and not others

The paper's contribution is **systems accounting with an honesty contract**: exact
wire format, a measured capacity boundary, a measured implementation speed-up with a
strict parity contract, and a coverage result with abstention reported separately
from error. A workshop or a short-paper track accepts exactly that.

What it is *not* yet: a confirmatory comparison. There is no external cohort and no
matched neural baseline. A top-tier main track will read that as "incomplete
comparison", and a hostile reviewer will say so in the first paragraph. We agree
with that reviewer in advance, which is why the limitation section says it plainly
rather than hiding it.

What changed with Gate B: the paper now has a *measured* finding that a reviewer
cannot dismiss as bookkeeping. Two configurations bought at 93.7 % and 98.4 % byte
savings retain only 0.4658 and 0.2641 localisation IoU, while `bounded289` buys
96.4 % and retains 0.8373. The coarse-grid route is dominated on both axes. That is
the sentence a workshop reviewer remembers, and it is the strongest argument for
submitting now rather than after Phase C.

---

## 2. Venue ladder

### Tier A — realistic now (Gate B *code* is done; submission-ready after the pixel run)

| Venue class | Fit | Length | What they will ask for | Status |
|---|---|---|---|---|
| **IEEE/CVF workshop track** (e.g. a CVPR/ICCV/ECCV workshop on medical imaging or media forensics) | Strong: workshops reward a precise, well-bounded systems result and fast review | 4–8 pp | one clear question, honest limits, reproducible artifact | **1 pixel run + polish away** |
| **ISBI / EMBS regional track** (not the retired ISBI 2027 draft — a fresh cycle) | Strong for medical-imaging framing | 4 pp | validation-stage medical relevance, ethics/licence statement | **1 pixel run away** |
| **IEEE/CVF workshop** alternate framing: localisation-contract comparison | Strong: PFF-WM reports 83.2\% IoU on ISIC 2019, which is exactly our coverage bar | 4–8 pp | a mask-definition-matched comparison | reachable *if* the comparator's licence permits; otherwise cited, not compared |
| **ACM IH&MMSec / media-forensics workshop** | Strong: the detached-vs-embedded contract framing is exactly their audience | 6–10 pp | matched comparator, threat model | needs at least one proactive comparator *or* a clear statement that the comparison is out of scope |
| **Journal short communication** (e.g. *Electronics*, *J. Imaging*, MDPI/IEEE Access) | Good: rewards artifacts and negative results, no page pressure | 6–12 pp | licence compliance, data-availability statement | **pixel run + one comparator** |

### Tier B — reachable after Phase C1 + one comparator

| Venue class | What is missing |
|---|---|
| ISBI regular paper, SPIE Medical Imaging | Phase C1 capacity sweep on 100 ISIC validation images; per-operator table in the supplement |
| ACM Multimedia / ICMR short paper | a licensed proactive-watermark comparator (EditGuard **requires** a written grant — see the licence gate) |
| IEEE TIFS / TDSC (regular) | external patient-grouped cohort (C3), Holm–Bonferroni-corrected comparison, full Merkle baseline measured |

### Tier C — explicitly out of scope for this artifact

CVPR/ICCV/NeurIPS/ICLR main tracks. They require a novel method with matched SOTA
comparisons on shared benchmarks. This paper claims neither. Aiming there would
guarantee a reject and burn a cycle; the same work as a workshop paper + journal
extension is a better use of the evidence.

---

## 3. The two-step publication plan

1. **Now: archive the workshop/short paper.** It carries the wire-format accounting,
   the capacity/latency measurement with its parity contract, and the validation
   coverage result. Venue-agnostic source means we choose late, once the pixel run
   is in, without rewriting anything.
2. **Next: extend to a journal article.** Add C1 (capacity sweep on real validation
   images), C2 (a *licensed* proactive comparator with PR-AUC and fixed-FPR
   sweeps) and C3 (SIIM-ISIC 2020, patient-clustered CIs, prevalence-weighted
   sensitivity analysis). The supplement already specifies the Merkle proof format
   so that comparison is a measurement, not a claim.

Splitting this way is what lets step 1 happen without overclaiming: the workshop
paper cites only what is measured, and the journal extension cites the rest.

---

## 4. Submission checklist (copy into the issue tracker)

### Evidence
- [x] Gate B executed: `python scripts/run_conference_gates.py --strict` exits 0
- [x] `full16` / `full32` show *measured configuration* in `track_a_serialized_costs.csv`
- [x] Discrepancy report vs. the v1 returned records attached to the PR
- [x] Public-key SHA-256 recorded out of band and quoted in the supplement
      (`094110433e82206bb32f98b159bf0a88dfb22d066cfc1f9ebf4ea30d566678fd` in
      `paper/supplement.tex` artifact manifest)

### Manuscript
- [x] `python scripts/check_paper_sources.py` passes, including the anti-contradiction rule
- [x] Page count in target band from a **real** compile: CI run 49880400228 measured
      IEEE 4 pp / ACM 5 pp / LNCS 10 pp, all within ceiling with 0 overfull boxes
- [x] Every figure is vector (4 PDFs in `paper/figures/`, no raster photographs)
- [x] Reference list verified author-by-author (24 entries, full author lists + DOIs;
      the checker now fails if a placeholder returns)
- [x] AI-use statement prepared (`docs/AI_USE_DISCLOSURE.md`); paste the short form
      into the submission system if the venue asks

### Compliance
- [x] ISIC CC BY-NC 4.0 attribution present as `\subsection{Data availability and licensing}` in `paper/03_methods.tex`
- [x] No EditGuard/OmniGuard checkpoint, code or derived figure redistributed
      (only our own analysis scripts that *call* an externally-supplied checkpoint
      are tracked; no upstream weights or code)
- [x] Double-blind: `check_anonymity()` enforces no repository URL, institution,
      e-mail or acknowledgement block in the numbered modules
- [x] `deliverables/GATE_REPORT.json` committed at the tag (12 pass / 0 fail)

### Release
- [x] Tag `v1.0-conference` created **only** after all gates pass
- [x] Release assets: gate report, figure PDFs tracked in Git at the tag;
      GitHub Release published (asset upload via `gh release upload` failed due to
      sandbox network restrictions on `uploads.github.com` — all files are in Git)
- [x] `CITATION.cff` present, version `1.0.0` matching the release tag;
      a DOI field will be added when the venue issues one

---

## 5. What would change this plan

* **If the pixel run reveals a discrepancy with the v1 records** → stop, investigate,
  and keep the paper at "returned records" scope. Do not paper over it.
* **If the pixel run shows `bounded289` *does* produce maps on some global
  operations** → that is a real finding; rewrite the coverage section rather than
  forcing the earlier narrative.
* **If the compiled locator gives a smaller speed-up on a reviewer's machine** →
  the parity claim stands and the ratio is reported as machine-dependent. The paper
  already says so.
* **If an EditGuard/OmniGuard licence grant arrives** → C2 becomes runnable and the
  workshop paper can optionally add the comparator; the framing ("separated
  contracts") already accommodates it.
