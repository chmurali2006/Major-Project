# Project Context — Conference Review Package

**Purpose:** A single, consolidated context folder for reviewing the complete project
with a conference agent. It maps all work to the three research pillars, records
what is completed, what is blocked, what remains, and links every relevant Drive
file and in-repo artifact.

**Status snapshot:** 2026-12-17 UTC
**Repository:** `chmurali2006/Major-Project`
**Active branch:** `arena/d6febef3-major-project`
**Paper DOI:** `doi:10.1016/j.iswa.2026.200684`

---

## Start here

| Document | What it covers |
|---|---|
| [THREE_PILLARS.md](THREE_PILLARS.md) | The three research pillars — Protection, Detection, Diagnosis Safety — with every method, result, and artifact mapped to each |
| [STATUS_REGISTER.md](STATUS_REGISTER.md) | Completed work, blocked items, and the remaining critical path with exact blockers |
| [DRIVE_FILES.md](DRIVE_FILES.md) | Every file uploaded to Google Drive, with links and a one-line description |
| [PROJECT_CONTEXT_MASTER.md](../PROJECT_CONTEXT_MASTER.md) | The authoritative crosswalk of methods, results, provenance, and safe boundaries |
| [docs/CONFERENCE_READINESS.md](../docs/CONFERENCE_READINESS.md) | One-page submission readiness matrix (28 items) |
| [PHASE_3_KAGGLE_RUNBOOK.md](../PHASE_3_KAGGLE_RUNBOOK.md) | Step-by-step Kaggle execution guide for all three pillars |

---

## Three pillars at a glance

The project is organised around three distinct contracts in dermoscopic-image
integrity. They are **not** one validated end-to-end system, and their numbers
must not be pooled into a single benchmark.

| Pillar | Question | Key methods | Status |
|---|---|---|---|
| **1. Protection** | How is image content marked, signed, or watermarked to enable later integrity checks? | Signed tile grids (Merkle, bounded syndrome), EditGuard watermark, WAM, Protocol-v2 RGB-HMAC | ✅ Implemented, measured, CI-enforced |
| **2. Detection** | Where are changes indicated, at what resolution, with what false positives and storage cost? | Track A localization, multiscale edit battery, Merkle comparator, capacity/latency benchmark | ✅ Measured on 500-image validation cohort |
| **3. Diagnosis Safety** | How do markings and edits alter a frozen classifier's outputs? Are patient-level intervals honest? | T1 multi-architecture classifier validation, EditGuard paired validation, C3 SIIM-ISIC 2020 patient-clustered bootstrap | ✅ T1 + C1/C2 measured; C3 screening notebook ready for Kaggle run |

See [THREE_PILLARS.md](THREE_PILLARS.md) for the full mapping.

---

## Conference readiness summary

**Submission gate:** 12 pass / 0 fail / 0 blocked (`deliverables/GATE_REPORT.json`)
**Hostile-reviewer gate:** 12 pass / 0 fail / 0 blocked (`deliverables/GATE_HOSTILE_REVIEWER.json`)
**Paper compilation:** All three venues (IEEE, ACM, LNCS) compile with zero overfull
boxes — CI run 49727466185, confirmed on final head 49728237490.

**What is done and enforced:** Every item that does not require medical-image pixels
in the repository. All CI gates pass `--strict` from a clean clone.

**What remains (blocked or needs Kaggle runs):**

| Item | Status | Blocker |
|---|---|---|
| C1 multiscale edit battery on real images | ✅ DONE | Executed 2026-12-09, 15,000 rows, 0 violations |
| C2 MIT WAM validation on real images | ✅ DONE | Executed 2026-12-09, PSNR 43.34 dB, 0 violations |
| C3 SIIM-ISIC 2020 patient-clustered screening | ✅ DONE | 33,126 screened, 26,693 flagged, 1,978 clusters dropped, 279 remain |
| C3 SIIM-ISIC 2020 inference notebook | ✅ DONE | Export validated: 5,000 images, 1,574 patients, B=10,000 (optional re-run with committed manifest) |
| Neural comparator baseline (EditGuard/OmniGuard) | 🚫 BLOCKED | Licence: neither upstream repo ships a usable licence |

Full detail in [STATUS_REGISTER.md](STATUS_REGISTER.md).

---

## How to review this package

1. Read [THREE_PILLARS.md](THREE_PILLARS.md) to understand the research structure
   and what each pillar contributes.
2. Read [STATUS_REGISTER.md](STATUS_REGISTER.md) for the current state — what is
   measured, what is calculated, what is blocked.
3. Reference [DRIVE_FILES.md](DRIVE_FILES.md) for the Drive-uploaded documents.
4. For the manuscript itself, see [`paper/`](../paper/) (venue-agnostic LaTeX) and
   [`docs/VENUE_AND_SUBMISSION_PLAN.md`](../docs/VENUE_AND_SUBMISSION_PLAN.md).
5. For reproduction, see [PHASE_3_KAGGLE_RUNBOOK.md](../PHASE_3_KAGGLE_RUNBOOK.md)
   and [`RUNNING.md`](../RUNNING.md).

**Hard boundaries:** No medical pixels, weights, or keys are tracked in Git. The
500-image ISIC holdout and PH2 are never opened for additional analysis. All claims
are evidence-bounded; no clinical benefit, SOTA, or deployment claim is made.
