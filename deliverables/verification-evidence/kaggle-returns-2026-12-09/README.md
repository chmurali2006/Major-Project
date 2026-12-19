# Returned Kaggle exports — 2026-12-09

Three returns checked on 2026-12-09, plus the M1 evidence carried forward from
2026-12-07. Every digest below is re-verified on every read by
`scripts/summarise_returned_exports.py --returns <this folder>` or
`scripts/check_submission_gate.py`, so a substituted file is refused rather than
averaged in. Nothing in `digest.json` is hand-typed.

| export | archive sha256 | role |
|---|---|---|
| `multiscale-edits-v3-export.zip` (M1) | `615ab666f61a310bee31744a2dbf0732905b3b9d876917f3b9ae4849c12886ff` | byte-identical copy of the 2026-12-07 return; re-referenced, not re-downloaded |
| `wam-mit-export.zip` (WAM) | `8ee4cb4c6a9f8d38cb0f4601302b87675db1ccdd5433cde7ef998b5b739e2079` | re-run after fix `dfc6f98` (family-qualified case keys, battery-size check, regression test) |
| `classifier-missing-cases-export.zip` | (see `classifier-missing-cases-export/manifest.json`) | first return of the missing-cases hand-off |

`m1-*.json` are byte-identical to `kaggle-returns-2026-12-07/m1-*.json` (same archive,
same shas); this folder is self-contained so the 2026-12-09 digest can be regenerated
without reaching back. Git stores the content-addressed blobs once.

## WAM re-run — the `classic_tamper` case now exists

The 2026-12-07 return predates fix `dfc6f98`; its `copy32` slot silently carried the M1
multi-scale condition and the paper's classic 32×32 tamper case was lost. The re-run
reports **15 cases under 15 names** and `classic_tamper` in the family set —
`multiscale_localised::copy32` now carries the M1 condition explicitly. Measured:
fidelity mse 5.02e-05, PSNR 43.34 dB, SSIM 0.9783; intact 32-bit accuracy 1.0;
`invariant_violations: 0`, `flag_count: 0`.

Case-level localisation AUCs are unchanged to five decimals except `copy32`:
`classic_tamper` 0.1124 and `multiscale_localised::copy32` 0.1371. The operating-point
rows now record `interpretable_as_localisation: true` with `pooled_pixel_auc` 0.5431,
`pooled_pixel_stride` 8, `pooled_pixels` 15,360,000; the 2026-12-07 export had no
`pooled_pixel_auc` field and recorded no interpretability verdict.

Against the 2026-12-07 run: case keys differ only by the added
`multiscale_localised::copy32`; worst |case-metric| difference is 0.0248 (that same
`copy32` split); every other case matches to four decimals. The re-run is a fresh
measurement on the same checkpoint, cohort and protocol, not a re-scoring of the old
rows.

**Decision recorded (owner-directed, 2026-12-09 session):** the re-run is folded into
the paper. `scripts/check_submission_gate.py` reads this folder, so gate item 7 reflects
the fixed battery (15 cases, four families). `paper/tables/wam.tex` was regenerated from
this folder's digest (`scripts/build_multiscale_wam_tables.py --returns
.../kaggle-returns-2026-12-09`): the single `copy32` row splits into `classic_tamper`
(AUC 0.112) and `copy32 (multiscale localised)` (AUC 0.137), and the footnote now
records the pooled pixel AUC (0.5431, stride 8) instead of the "predates the field"
sentence. `paper/04_results.tex` was updated to match (fifteen cases across four
families; benign mean AP range 0.60–0.999; pooled AUC ~0.543, essentially at chance).
`paper/tables/multiscale.tex` is unchanged (identical M1 digest). The 2026-12-07 folder
is retained as the historical pre-fix return; do not regenerate tables from it.

## classifier-missing-cases-export — two of the four protocol cases

`densenet121_aug` and `resnet50_aug`, scored on `copy64`, `ellipse_inpaint` and
`intact` (500 images each, probs sum to 1); `densenet121_base` was not in the hand-off,
and `wam_mit_intact` / `wam_mit_jpeg70` are reported in `cases_unavailable` because the
run had no `wam_mit.pth` attached. Cohort sha256 prefix `c524a43f…` matches the frozen
cohort. `probabilities.json` sha256 `f1cd6475…` matches the manifest.

The archive/supplement `intact` cross-check passed with atol 1e-5: identical checkpoint
shas and source-pixel shas in both runs; the 2026-12-07 T1 archive scored on one GPU
session, this run on another, and the largest single-image probability difference is
1.8e-06 (6 of 500 images exceed 1e-6 for `resnet50_aug`). atol 1e-6 failed on those six
images; that is cross-session float drift on identical weights and pixels, not a label
or pixel mismatch. All ten paper-operator metrics recomputed from the archive are
unchanged to 1e-15.

`classifier-mechanism-v1.json` was regenerated from the T1 archive plus this supplement:
10 cases for `densenet121_base`, 12 each for `densenet121_aug` and `resnet50_aug`. The
two WAM cases remain declared unavailable.

## What these exports cannot support

- No TEST-split, PH2, or external-cohort claim.
- No patient-level classifier claim: the ISIC validation cohort carries no usable patient
  grouping; the patient-clustered intervals live in `deliverables/siim-patient-
  bootstrap-export/` instead.
- No ranking of WAM against the detached constructions, and no cryptographic claim from
  statistical detection.
