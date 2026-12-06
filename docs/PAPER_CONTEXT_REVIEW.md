# Paper context review — everything the manuscript claims, and how strong each claim is

**Purpose.** Read this before you read `paper/`. It states what the paper asserts, where
every number comes from, what a hostile reviewer will attack first, and what I found
wrong while compiling it. It is written so you can judge the submission without
re-deriving it from the artifacts.

**Status of this document:** compiled 2026-12-05 from source at commit `feffd4e`
(branch `arena/d6febef3-major-project`). Every number below was read out of the
committed artifacts in this review, not recalled. Re-run `scripts/check_paper_sources.py`
and `scripts/check_page_budget.py` to confirm the state yourself.

---

## 0. Verdict in one paragraph

The paper has one genuinely publishable finding, a clean honesty contract, and no
novel method. The finding is that **the obvious way to shrink detached integrity
evidence — use a coarser tile grid — is a bad trade**, losing far more localisation
quality than its byte saving suggests, while a bounded signed syndrome gets the same
96 % saving and keeps the finest map. That is a real measurement on 500 real
validation images, and it is the sentence a workshop reviewer remembers. What the
paper does *not* have: a matched neural baseline, an external cohort, a novel
algorithm, or a second dataset. As a workshop or short paper it is ready modulo
defects (§6). As a main-track submission it is not close, and should not be aimed
there.

---

## 1. The claim, stated plainly

**Title:** *Detached integrity evidence under a localisation budget: storage,
verification latency, and map coverage for 512 × 512 RGB images.*

**One-question thesis:** under a fixed 512 × 512 RGB representation, how do
serialized evidence size, verification time and fine-map coverage trade off between
complete signed tile digests and a bounded signed syndrome?

**Explicitly out of scope** (stated in the introduction): whether a lesion was
removed, whether a diagnosis changed, and whether one method family beats another.
Ground truth is exact decoded-RGB difference, never semantic tissue change.

**Contributions, as the paper enumerates them:**

1. Exact serialized-byte accounting for the evidence configurations at 512², with
   packet overhead explicit and sizes reproduced by closed-form equations that a
   unit test asserts.
2. A measured coverage result: maps available for all 500 images on localised
   conditions; the bounded decoder abstains on all 3,500 global-operation records
   while complete digests still emit maps. Abstention is counted separately from
   zero-IoU error.
3. A measured capacity/latency characterisation: exact recovery while the
   changed-tile count `k ≤ t`, refusal past it, and a compiled locator that removes
   most of the bounded configuration's verification cost at bit-identical parity.

**The memorable finding** (this is the paper's strongest asset):
`bounded289` reaches 96.45 % byte saving and keeps 0.8373 IoU, while `full16` buys
93.73 % and keeps only 0.4658, and `full32` buys 98.42 % and keeps 0.2641. Coarse
tiles are not a shortcut to small evidence; they are a localisation cliff.

---

## 2. Complete evidence inventory

Twenty-five thousand rows — 500 images × 10 operators × 5 configurations — executed
with the guarded v2 runner. `test_accessed: false`, `invariant_violations: 0`,
`completed: true`.

### 2.1 Serialized size (exact, closed form, unit-test asserted)

| Config | Grid / budget | Bytes | Saving vs `full4` | Outcome |
|---|---|---:|---:|---|
| `full4` | 4 × 4 px | 524,378 | 0.00 % | measured |
| `full8` | 8 × 8 px | 131,162 | 74.99 % | measured |
| `full16` | 16 × 16 px | 32,858 | 93.73 % | measured |
| `full32` | 32 × 32 px | 8,282 | 98.42 % | measured |
| `bounded64` | t = 64 | 4,220 | 99.20 % | wire-format only |
| `bounded128` | t = 128 | 8,316 | 98.41 % | wire-format only |
| `bounded289` | t = 289 | 18,620 | 96.45 % | measured |
| `bounded320` | t = 320 | 20,604 | 96.07 % | wire-format only |

Equations: `S_full(b) = 26 + 32(512/b)² + 64`; `S_bnd(t) = 28 + 32 + 64t + 64`.
Both are asserted against the implementation by a unit test, so a table cannot drift
from the code that produces packets. **All eight byte values were independently
confirmed** against the executed run's own `evidence_bytes` field, which agrees
exactly with the closed forms.

### 2.2 Coverage and localisation quality (500-image ISIC 2019 validation split)

Pixel IoU, computed only where a map exists. Missed pixels are **0 in every one of
the 50 measured cells** — every error the measured configurations make is a false
positive.

| Config | Bytes | Copy 32² | Δ vs `full4` | Blur surrogate | Δ vs `full4` | Extra px / image |
|---|---:|---:|---:|---:|---:|---:|
| `full4` | 524,378 | 0.8373 | — | 0.7946 | — | 205 |
| `full8` | 131,162 | 0.6797 | −0.1576 | 0.6436 | −0.1510 | 499 |
| `full16` | 32,858 | 0.4658 | −0.3715 | 0.4409 | −0.3537 | 1,206 |
| `full32` | 8,282 | 0.2641 | −0.5732 | 0.2498 | −0.5448 | 2,953 |
| `bounded289` | 18,620 | 0.8373 | 0.0000 | 0.7946 | 0.0000 | 205 |

`bounded289` and `full4` agree pixel-for-pixel on both localised conditions. The
paper presents this as a consistency check, not as an independent result — correct,
since both share the 4-pixel grid.

Coverage: 500/500 maps for all five configurations on both localised conditions.
`bounded289`: **0/3,500** maps on the seven global operations; every grid
configuration: 3,500/3,500.

### 2.3 Global-operation behaviour (the abstention result)

| Condition | `full4` IoU | `full32` IoU | `bounded289` |
|---|---:|---:|---|
| JPEG 70 | 0.9611 | 0.9595 | abstains |
| JPEG 85 | 0.9368 | 0.9319 | abstains |
| JPEG 95 | 0.8959 | 0.8913 | abstains |
| Resize 90 + restore | 0.6752 | 0.6628 | abstains |
| Contrast 0.9 | 0.9992 | 0.9991 | abstains |
| Contrast 1.1 | 0.9893 | 0.9837 | abstains |
| Gaussian σ = 0.5 | 0.5765 | 0.5589 | abstains |

`full4` extra pixels on JPEG 70: 5,060,697 over 500 images ≈ 10,122 px/image, about
3.9 % of the frame — large, but the map is honest about it because a recompression
genuinely changes nearly every tile.

### 2.4 Capacity transition (seeded synthetic RGB, not medical pixels)

Sweep over `k ∈ {0, 1, 8, 32, 64, 128, 256, 289, 290, 350}` for `t ∈ {8, 64, 289}`.
Fine-map availability is **100 % exactly while `k ≤ t`** and **0 % immediately
after**. Sharp, not gradual — the failure mode is refusal at a known threshold.

### 2.5 Verification latency (`t = 289`, one CPU, median of 3)

| Changed tiles `k` | Reference (s) | Compiled (s) | Ratio | Map |
|---:|---:|---:|---:|---|
| 0 | 0.015 | 0.015 | 1.00× | yes (intact) |
| 1 | 1.392 | 0.543 | 2.57× | yes |
| 8 | 1.389 | 0.541 | 2.57× | yes |
| 32 | 1.566 | 0.553 | 2.83× | yes |
| 64 | 1.786 | 0.555 | 3.22× | yes |
| 128 | 2.316 | 0.592 | 3.91× | yes |
| 256 | 3.736 | 0.722 | 5.18× | yes |
| **289** | **4.240** | **0.794** | **5.34×** | yes |
| 290 | 1.453 | 0.573 | 2.54× | no (abstains) |
| 350 | 1.474 | 0.575 | 2.56× | no (abstains) |

Parity contract, asserted not inferred: **0/18** signing mismatches, **0/180** verdict
mismatches, **0/180** map mismatches, **0** locator-coefficient mismatches. Packets
are byte-identical, so the ratio describes two implementations of one contract.
Signing: 1.38 → 0.54 s at `t = 289`; 0.33 → 0.14 s at `t = 64`.

### 2.6 Provenance chain (what backs all of the above)

- 13/13 `source_sha256` match the shipped code bundle; bundle digest `fc55d33a…`
- cohort manifest `c524a43f…`, pinned in the runner, refuses to start on mismatch
- returned public key `094110433e82…`, packaged with its fingerprint
- image IDs exact match against the cohort; `derived-summary.json` is 40 KB and
  regenerates both committed CSVs byte-identically
- Gate B discrepancy report: **0 unexplained discrepancies** vs the v1 returned
  records; v1 parity exact on 6/6 comparable cells

---

## 3. What the manuscript actually contains

Body 3,315 words (appendix 422 more, excluded from the budget), 3 tables, 1 figure,
13 references. Estimated length: IEEE **4.76 pp** (ceiling 6), ACM **4.93 pp**
(band 6–10), LNCS **6.97 pp** (band 8–10).

| Module | Words | What it asserts |
|---|---:|---|
| `00_abstract` | 237 | The whole trade-off in one paragraph; half-sizes, coverage, abstention, 5.3× latency, and the "five measured / three wire-only" scope statement |
| `01_introduction` | 542 | Verification ≠ localisation; the single systems question; three contributions; provenance paragraph distinguishing v1 returned records from v2 executed evidence |
| `02_related_work` | 433 | Watermarking for localisation (Wong, Yeung–Mintzer, Fridrich, Celik, EditGuard, OmniGuard, WAM); medical derivatives (PFF-WM, MedSign); non-embedding integrity (DICOM PS3.15, Ouda); coding ingredients; Merkle positioning |
| `03_methods` | 634 | Wire format and the two size equations; GF(2^16) syndrome construction with field polynomial `0x1100b`; ten operators and exact pixel truth; compiled locator and parity contract; hardware/protocol recording; authorization and split discipline |
| `04_results` | 763 | Size table; coverage degradation; abstention on global ops; capacity phase transition; latency; explicit "what is and is not measured" |
| `05_limitations` | 448 | Eight numbered limits: three wire-only budgets, two evidence sources, no patient-level inference, excluded splits, no external cohort or neural baselines (licence), surrogate operators, epistemic limits of pHash/timestamps/keys, benchmark scope |
| `06_conclusion` | 258 | Restates the trade-off; frames the speed-up as an implementation improvement; three gated follow-ups |
| `supplement` | 413 | Track D negative result (12-image QIM pilot, failed its pre-registered gate); seed rule; wire derivation; artifact manifest; Merkle proof specification (specified, not measured) |

**Anonymisation:** no institution, URL, e-mail or acknowledgement block appears in
any numbered module; `check_anonymity()` fails if one returns. Author metadata lives
only in `main.tex`.

---

## 4. Framing decisions worth your scrutiny

These are choices, not facts. You may disagree with any of them.

1. **"Detached evidence" rather than "watermarking."** Deliberate: the paper never
   touches a pixel, so comparing against EditGuard or PFF-WM on their terms would be
   a category error. The cost is that reviewers from the watermarking community will
   ask where the comparison is. The paper answers in §Limitations: the comparison is
   absent, not unfavourable.
2. **Abstention reported separately from error.** This is the paper's methodological
   selling point and its most defensible claim. A decoder that says "I cannot
   localise this" is more useful than a map of zeros.
3. **No neural baseline, stated as a licence decision.** EditGuard and OmniGuard
   ship no LICENSE file (`license: null` on both upstream repos). The paper says
   plainly that publishing numbers from those checkpoints on assumed permission is
   not something the authors will do. Reviewers may read this as an excuse; it is
   also genuinely correct.
4. **PFF-WM cited, not compared.** It reports 97.6 % detection and 83.2 % IoU on
   ISIC 2019 — close to our 0.8373 bar, which makes the omission conspicuous. The
   justification is that the contracts differ (embed vs detached) and mask
   definitions are unmatched. A reviewer may not accept that.
5. **Synthetic pixels for capacity/latency.** Necessary for a controlled `k` sweep.
   The paper never pools synthetic and medical results, and says so twice.

---

## 5. The ten questions a hostile reviewer will ask

| # | Question | Prepared answer | Strength |
|---|---|---|---|
| 1 | Where is the comparison to EditGuard / OmniGuard / PFF-WM? | Different contract (embedded vs detached); no upstream licence; explicitly declared absent | **Weakest point.** Rests on scope + ethics, not evidence |
| 2 | One dataset, 500 validation images, no external cohort? | Validation-stage systems evaluation; SIIM-ISIC 2020 gated; holdout and PH2 untouched | Moderate — acceptable at workshop scale |
| 3 | Your "finding" is that coarse tiles are worse. Isn't that obvious? | Nobody has measured it on a matched grid at equal byte budget; the size of the loss (0.47 vs 0.84 IoU at 94 % vs 96 % saving) is not obvious | **Moderate-to-good**, if framed as the headline |
| 4 | Why is `bounded289` better than just using `full4`? | 96.45 % smaller at identical maps | Good |
| 5 | Why `t = 289`? | The real reason, from `docs/DESIGN_REVIEW.md`: a typical 64 × 64 patch changes 256–289 tiles at the 4-px grid, so the earlier radius of 64 was insufficient; 289 = 17² is the smallest square-tile budget that covers that patch plus grid-edge spill. **The paper never says this** — it presents 289 as an unexplained constant | **Needs one clarifying sentence in §Methods** |
| 6 | Abstaining on JPEG is a failure, not a feature | It is a *known* boundary; a deployer can route global-transformation cases to a different contract. Complete digests "succeed" there only by flagging nearly every tile | Good, if stated as a routing decision |
| 7 | 5.3× is on one CPU, two seeds — is that real? | Parity is asserted bit-for-bit; ratio is machine-dependent and labelled so; claim is within-machine only | Good |
| 8 | Is `bounded289` secure? Could an attacker forge a low-weight syndrome? | **Not addressed anywhere in the paper.** The threat model is absent | **Gap.** A forensics reviewer will ask this |
| 9 | IoU on global operations is ~0.86 — how? | Because "changed" truth covers most of the frame, IoU saturates and is nearly vacuous there. The paper quotes only σ = 0.5 (0.5765) | **Fragile.** Recommend dropping the global IoU column or explaining saturation |
| 10 | Is this reproducible? | Fresh clone verifies its own tables from a 40 KB committed aggregate; six gates pass with `--strict`; artifact-evaluation path documented | **Strong** — this is above workshop average |

---

## 6. Defects found during this review

Ordered by how much damage each does if a reviewer sees it. All are fixable without
new experiments.

### D1 — HIGH. The prose still says `full16` / `full32` were never measured.

The tables say `Observed outcome: yes` for both, and the evidence has 500 outcomes
each. But six places in the text contradict the table:

| Location | Current text |
|---|---|
| `00_abstract.tex:10` | "the 16- and 32-pixel grids give 32,858 B and 8,282 B **by closed-form accounting**" |
| `01_introduction.tex:26` | "a measured coverage result for the **three** configurations with validation outcomes" |
| `04_results.tex:13` | "they appear because their byte counts follow from Eq. 1, **not because a validation outcome exists for them**" — flatly false now |
| `04_results.tex:107` | "five configurations have validation outcomes and three are wire-format only" — this sentence is *correct* (the three are `bounded64/128/320`), but it sits under a paragraph that has just denied outcomes to `full16`/`full32`, so it reads as backing the wrong count |
| `05_limitations.tex:8` | "Three budgets are sizes, not observations" — correct in intent (`bounded64/128/320`), but the following paragraph re-describes all coverage numbers as unreplayed v1 records, which undercuts the v2 evidence |
| `06_conclusion.tex:21` | "executing the guarded five-configuration validation run **to replace the two calculated cells with observations**" — that run has happened |

A reviewer who reads the table and then the text finds the paper arguing against its
own result, and the *strongest* finding (coarse-grid collapse) gets buried under a
stale caveat. **This is the single most important thing to fix.** Note also that
`check_paper_sources.py` passes today: it checks that quoted numbers are *present*,
never that a "no outcome" statement is *absent*. That blind spot is why this
survived Gate B.

### D2 — HIGH. "Dominated on both axes" is overstated for `full32`.

`04_results.tex` says a coarse-grid design "is therefore dominated on both axes by
the bounded construction." True against `full16` (18,620 B < 32,858 B, and
0.8373 > 0.4658). **False against `full32`**, which is 8,282 B — 2.25× smaller than
`bounded289`. The honest statement is: `bounded289` strictly dominates `full4`,
`full8` and `full16`; against `full32` it pays 10,338 additional bytes for +0.573
IoU and 14× fewer false-positive pixels. As written, a careful reviewer catches a
false dominance claim in the paper whose selling point is not overstating.

### D3 — MEDIUM. The v1/v2 provenance framing is now inaccurate.

`05_limitations.tex:14` still says coverage numbers are "returned validation records
whose signatures were checked … but whose operators were not replayed from source
pixels in our environment." That described v1. The v2 run *did* replay the operators
from source pixels with the committed runner and the pinned cohort digest. Accurate
wording distinguishes: *v1* = returned records, structure-checked only; *v2* =
executed by the authors with the committed runner in a recorded environment, not
re-executed inside the review sandbox. Right now the text undersells its own
evidence.

### D4 — MEDIUM. No data-availability / attribution statement in the manuscript.

`docs/VENUE_AND_SUBMISSION_PLAN.md` §4 carries an unchecked item: "ISIC CC BY-NC 4.0
attribution present in the paper's data statement." There is no such statement in
`paper/` — `grep` finds no licence text. Most venues require it, and it is a hard
blocker for IEEE/ACM/Springer submission systems. ISIC 2019 is CC BY-NC 4.0, so the
paper needs a short statement plus a non-commercial-use note.

### D5 — MEDIUM. No threat model.

Nothing in the paper states what an adversary may do. A forensics or security
reviewer will assume the worst. Two or three sentences in §Methods would cover it:
the adversary may modify pixels but not the signed sidecar; the signature is over
the ordered digest root, checked before any map is exposed; the bounded syndrome is
not claimed to be a secure sketch against an adversary who knows `t`.

### D6 — LOW. Global-operation IoU column is nearly vacuous.

The seven global conditions change most of the frame, so "changed tile" truth covers
almost everything and IoU saturates near 0.86 for every grid configuration — the
column cannot separate them. It is currently defensible only because the paper quotes
σ = 0.5 (the one low value). Cleaner: report `Maps` and `Extra px` for global
operations and drop the IoU column, or add one sentence on why it saturates.

### D7 — LOW. Documentation drift outside `paper/`.

`docs/CONFERENCE_READINESS.md` still says 520 tracked files and "5 gates"/"5/5"
(items 1, 13, 19a); reality is **538** files and 6 gates. `docs/VENUE_AND_SUBMISSION_PLAN.md`
§1 still labels `full16`/`full32` as unmeasured in the claim ledger and describes the
coverage row as "not replayed". These are the documents a collaborator reads first.

### D8 — LOW but blocking at submission. No TeX engine has ever compiled this.

Page counts (4.76 / 4.93 / 6.97) are calibrated *estimates*, not compiles. Before
submission someone must run `paper/build.sh` in a real TeX environment and confirm
the class swap works (`IEEEtran` / `acmart` / `llncs`) and that
`figures/capacity_latency.pdf` renders correctly at column width. Expect up to half a
page of drift, and possible `siunitx`/`booktabs` incompatibilities under
`acmart`.

### D9 — LOW. The run directory is dated `2026-12-06`, one day after today.

Cosmetic, but under this project's own chronology rule, future-dated timestamps are
not citable as authenticated run dates. Do not put that date in the paper.

### D10 — LOW. One figure is thin for a 6-page paper.

Panel A is the capacity transition (a step function) and Panel B the latency curve.
Neither is visually surprising. A third panel — bytes vs IoU for the five measured
configurations, with `bounded289` plotted against the grid family — would make the
domination argument visible instead of verbal. It is the paper's main result shown as
a picture. This is the highest-value cosmetic improvement available and needs no new
data (the numbers are in §2.1–2.2).

---

## 7. What the paper deliberately does not claim

Worth checking that you agree with each exclusion, because these are the places a
reviewer may feel a hole:

- no novel hash, signature scheme, error-correcting code, or state-of-the-art result
- no semantic or clinical conclusion from any IoU
- no patient-level inference, no confidence interval treated as clustered
- no claim that perceptual hashing proves zero duplicate overlap
- no claim that wall-clock timestamps attest when a run happened
- no claim that the packaged public key authenticates the issuer
- no matched comparison with any embedded-watermark method
- no external cohort; the 500-image holdout and PH2 are untouched and uncited
- no pooling of synthetic pixels with medical pixels, anywhere
- Track A, Track C, T1, EditGuard, Track D, Protocol-v2 RGB-HMAC and historical
  ISIC 2018 results are never merged into one benchmark

---

## 8. Strength assessment

| Axis | Rating | Note |
|---|---|---|
| Novelty of method | **Low** | Explicitly disclaimed; textbook ingredients |
| Novelty of empirical finding | **Moderate–good** | Coarse-grid collapse is measured, non-obvious in magnitude, and decisive |
| Evidence quality | **Good** | 25,000 rows, 0 invariant violations, exact v1 parity, provenance chain intact |
| Reproducibility | **Strong** | Fresh clone self-verifies; six gates; 40 KB committed aggregate |
| Honesty / claim discipline | **Strong in substance, currently undermined by D1/D2** | The paper is honest in intent and self-contradictory in text |
| Comparator coverage | **Weak** | No neural baseline, no external cohort, PFF-WM cited only |
| Presentation | **Adequate** | Clean prose, one undramatic figure, length fits three classes |
| Submission readiness | **~1 day of editing from workshop-ready** | D1–D6 are text fixes. D8 needs a real TeX run |

**Venue recommendation, unchanged:** an IEEE/CVF workshop on medical imaging or media
forensics (4–8 pp), or an ACM IH&MMSec-style workshop if the contract framing is
emphasised. The paper fits at 4.76 estimated pages — comfortably inside a 6-page or
8-page ceiling, with room to add the third figure panel and the threat model. Do not
aim at a main track; the comparator gap is fatal there and the work would burn a
cycle that a journal extension would use better.

---

## 9. Decisions I need from you

1. **Do you accept the framing** — "storage/latency/coverage trade-off on detached
   evidence, coarse grid dominated, bounded syndrome wins on localised edits" — as the
   claim you want to defend in public? Everything else in the document follows from
   this.
2. **Fix D1 and D2 now?** They are the difference between a paper that argues against
   its own best result and one that leads with it. I can do both in a single pass and
   add a checker rule so a "no outcome" claim can never coexist with a `yes` in the
   table.
3. **Add the third figure panel** (bytes vs IoU, showing domination)? No new data
   needed; it is the strongest visual the paper can have.
4. **Threat-model paragraph** — say yes and I will draft it conservatively, claiming
   only what the construction actually supports.
5. **Author names and affiliation** for `CITATION.cff`, and **venue choice** from the
   Tier A table in `docs/VENUE_AND_SUBMISSION_PLAN.md`. Both have been outstanding
   since Gate B closed; the tag `v1.0-conference` waits on them.

---

## 10. How to verify this document yourself

```sh
.venv/bin/python scripts/check_paper_sources.py     # structure, citations, number agreement
.venv/bin/python scripts/check_page_budget.py       # length estimate for ieee|acm|lncs
.venv/bin/python scripts/run_conference_gates.py --strict   # all six gates
```

To inspect the numbers directly:

```sh
python3 -c "import json;d=json.load(open('deliverables/verification-evidence/v2-run-2026-12-06/derived-summary.json'));[print(r['case'],r['method'],r['mean_pixel_iou_available_only'],r['fine_maps']) for r in d['groups']]"
```

Read the table source, not just the PDF: `paper/tables/bytes.tex`,
`paper/tables/coverage.tex`, `paper/tables/latency.tex` are all generated by
`scripts/build_paper_tables.py` from the CSVs and the benchmark JSON, so any
disagreement between table and evidence is a generator bug, not a transcription
error. Full discrepancy record:
`deliverables/verification-evidence/GATE_B_DISCREPANCY_REPORT.md`.
