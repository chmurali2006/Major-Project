# `legacy/` — archived Phase-1 prototypes (excluded from conference results)

Nothing in this directory may be cited as a result of the current conference
pipeline. It is retained for provenance and for the audit trail of earlier
decisions, not as evidence.

| Path | What it is | Why it is here |
|---|---|---|
| `legacy/runs/` | Receipts from the historical ISIC 2018 Task 1 (`isic-full-v8`) and PH2 pilot runs | Superseded study lines; PH2 is not a clean unused external test and ISIC 2018 results are excluded from confirmatory claims |
| `legacy/results/isic-study-v2/` | Outputs of the historical ISIC 2019 `isic-study-v2` run | Its exact image IDs cannot be recovered, so holdout overlap with the current cohort is unknown; excluded from outcome analysis |
| `legacy/prepare_ph2.py`, `legacy/prepare_ph2_public.py` | PH2 mirror preparation scripts | Historical instrument-validation path; no longer part of any supported workflow |

Two rules keep the archive honest:

1. **No number from `legacy/` appears in a manuscript table or figure.** The
   deterministic Track A tables are built only from `deliverables/verification-evidence/adapted-validation500-v1/`
   and the v2 outputs under `deliverables/verification-evidence/adapted-validation-v2-500/`.
2. **Receipt timestamps in `legacy/runs/` are historical records of system time.**
   They are not cryptographic attestations of when, how, or by whom a run was
   performed. Legacy timestamps after 2026-10-19 remain unresolved chronology and
   must not be cited as authenticated run dates.

The active pipeline entry point is documented in the top section of
[`../README.md`](../README.md).
