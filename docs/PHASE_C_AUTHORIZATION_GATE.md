# Phase C authorization gate (Tier-2 main-conference upgrades)

Phase C **has not been executed**. It requires three things this environment and
this session cannot supply: a GPU, the SIIM-ISIC 2020 corpus, and an explicit
owner decision. This document is the gate: no C1/C2/C3 code may run against
medical pixels until every box is checked by the owner, in writing.

## Preconditions

| # | Precondition | Owner action | Status |
|---|---|---|---|
| 1 | Gate B executed: `run_adapted_validation_v2.py` completed on the 500-image validation split with 0 invariant violations and 0 unexplained v1 discrepancies | run `deliverables/kaggle_adapted_validation_v2.ipynb`, return `attestation.json` + public-key fingerprint | **CLOSED** — 25,000 rows, 0 violations, 0 unexplained discrepancies (see `GATE_B_DISCREPANCY_REPORT.md`) |
| 2 | GPU budget authorized for a neural baseline | written authorization | **open** — and EditGuard/OmniGuard are no longer the intended target; see item 4a |
| 3 | SIIM-ISIC 2020 access accepted under its CC BY-NC 4.0 / Kaggle terms | accept terms, then download | **open** |
| 4 | EditGuard license resolved (see below) | written permission from upstream authors, **or** decision to keep EditGuard out of the paper | **blocking** |
| 4a | MIT-licensed alternative adopted instead | decision to use Meta FAIR WAM (`wam_mit.pth`, ICLR 2025, MIT) as the neural baseline, which removes the licence obstacle entirely | **recommended** — awaiting owner go-ahead |
| 5 | OmniGuard license resolved (same) | written permission **or** omit | **blocking** |

## Why items 4 and 5 block publication rather than execution

Audited 2026-12-05: `github.com/xuanyuzhang21/EditGuard` and
`github.com/xuanyuzhang21/OmniGuard` both contain **no license file** (GitHub API
reports `license: null`). Absent an explicit grant, the upstream authors retain
all rights. Running a checkpoint inside a private experiment is one thing;
publishing numbers computed from an unlicensed artifact, and worse redistributing
the checkpoint, is another. Until a grant exists, the paper must either

* omit neural baselines entirely and state the comparison as *planned, not run*, or
* describe them only as *external artifacts under unresolved license* with no
  redistributed weights and no derived per-image figures.

## C1 — capacity phase transition and Merkle proof-size control

Status: **Merkle control delivered without GPU; the capacity sweep on real images
is not.** The phase transition is measured on seeded synthetic RGB by
`scripts/benchmark_bounded_acceleration.py` (`t ∈ {8, 64, 289}`, `k ∈ {0,…,350}`) and
plotted in `deliverables/track_a_capacity_latency_figure.svg`. The Merkle
proof-size control is now executed rather than specified:
`scripts/benchmark_merkle_comparator.py` measures a 122-byte signed root plus 482
bytes per changed tile, crossing `bounded289` at `k = 39`. What remains is the same
sweep on the authorized ISIC validation images, plus the six-condition multi-scale
battery in `src/multiscale_edits.py`, whose runner is verified but has not been
executed on real pixels. Item 1 is closed, so both can now run — they need the
prepared pixels, not new authorization.

Contract to implement before any Merkle baseline is claimed:

* leaf hash: SHA-256 over the same 4×4-tile digest used by `full4`;
* tree: binary, leaf order = row-major tile index, depth `log2(16384) = 14`;
* proof: `14 × 32 B = 448 B` sibling path **per changed tile**, plus the 32-byte
  signed root;
* root signature overhead: 64 B Ed25519 (identical to the current sidecars);
* measured bytes for `k` changed tiles = `header + 32 + 64 + k × 448`, reported
  next to the bounded-syndrome size for the same `k`. Do not compare a Merkle
  schema against `bounded289` without stating that Merkle size grows with `k`
  while `bounded289` size is fixed.

## C2 — modern proactive-watermark parity and threshold sweeps

Required before a single row is published:

1. Verify continuous (pre-threshold) localization scores are obtainable; a
   binary-only output cannot support PR-AUC or fixed-FPR curves.
2. Recompute MSE/PSNR/SSIM **from source vs. marked RGB pixels**, not from
   upstream logs.
3. Evaluate on the same 10 deterministic operators (`seed = 2301 + idx`) as
   Track A. Any operator substitution must be declared.
4. Export score histograms and compute pixel PR-AUC / ROC-AUC plus pixel F1 / IoU
   at intact-image FPR ≤ 1 % and ≤ 5 %, in addition to the upstream defaults.
5. Write `deliverables/tables/master_7axis_comparison.csv` with the seven axes:
   sidecar bytes, pixel distortion, intact-image FPR, per-operator pixel IoU and
   complete target misses, map coverage/abstention, sign/embed seconds,
   verify/extract seconds. Keep detached cryptographic integrity and proactive
   neural watermarking as **separated contracts**; do not merge them into one
   ranking.

## C3 — external patient-grouped cohort (SIIM-ISIC 2020)

Implement `scripts/prepare_external_isic2020.py` with, in order:

1. exclude every `isic_id` present in ISIC 2019;
2. `pHash` + `dHash` at Hamming ≤ 8 against all 2,500 adapted ISIC 2019 images,
   dropping flagged images **and their whole `patient_id` cluster**;
3. state in the script docstring and in every report: *perceptual hashing screens
   for likely near-duplicates; it does not prove zero image or patient overlap*;
4. pre-declare the `patient_id`-grouped sampling scheme and the prevalence
   weighting before inference; commit `external_isic2020_manifest.json` and its
   SHA-256 **first**;
5. run inference exactly once, export raw logits, then compute patient-clustered
   paired bootstrap CIs (B = 10,000), Holm-Bonferroni correction over the primary
   operator family, ROC-AUC, PR-AUC, ECE, Brier score, and
   Δlogit_MEL (identically zero for detached sidecars by construction).

**Stop rule.** If C3 cannot be authorized or completed cleanly, omit external
confirmation and keep the manuscript scoped to validation-stage systems
evaluation. Never substitute the closed ISIC 2019 holdout or PH2.

## What must be in the paper either way

Report the abstention count separately from zero-IoU error; report neural
intact-image FPR prominently; label ISIC 2019 intervals image-level/descriptive;
label SIIM-ISIC 2020 intervals patient-clustered with predeclared prevalence
weighting; and state that wall-clock timestamps are not cryptographic attestation.
