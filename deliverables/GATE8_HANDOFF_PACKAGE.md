# Gate 8 Hand-off Package — Closing Submission Gate Item 8

**Status:** blocked on operator Kaggle execution. This document is the complete
hand-off. Nothing in the repository fabricates the four missing cases; the gate
item stays `blocked` until the return archive is ingested.

**What the gate needs.** Submission gate item 8 ("Dermoscopy justification via T1
AUC/ECE/Brier/logit") passes only when
`deliverables/verification-evidence/classifier-mechanism-v1.json` records all four
protocol cases — `copy64`, `ellipse_inpaint`, `wam_mit_intact`, `wam_mit_jpeg70` —
for both `densenet121_aug` and `resnet50_aug`, with ECE / Brier / AUC / logit-margin
decomposition per model. Currently `wam_mit_intact` and `wam_mit_jpeg70` are
unsupplied for both models (the two WAM cases need the neural embedder checkpoint).

## Required Kaggle execution

**Notebook:** `deliverables/kaggle_classifier_missing_cases.ipynb`
(latest version; also in the Drive context folder as `kaggle_classifier_missing_cases_v7.ipynb`).

**Attach these Kaggle inputs:**

| # | Input | Notes |
|---|---|---|
| 1 | `andrewmvd/isic-2019` dataset | provides the validation pixel tree; the notebook locates it by content, not folder name |
| 2 | `t1-checkpoints-v1.zip` | containing `densenet121_aug/best.pt` and `resnet50_aug/best.pt` (the two frozen T1 checkpoints; never committed to Git) |
| 3 | `wam_mit.pth` | the MIT-licensed watermark-anything checkpoint (upstream `dl.fbaipublicfiles.com/watermark_anything/wam_mit.pth`); the notebook asserts its presence rather than installing anything |

**Notebook behaviour.** The notebook rebuilds each validation image's exact RGB from
the frozen cohort (cohort SHA-256 `c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42`),
builds the four cases deterministically (`copy64` / `ellipse_inpaint` via the M1
operators; `wam_mit_intact` via the WAM embedder; `wam_mit_jpeg70` via embed then the
JPEG70 operator), scores both classifiers, and exports `probabilities.json`.

## What to return

After the Kaggle run, return the notebook's export (`probabilities.json` and the
sidecar receipts it writes) to this repository. Ingestion steps, performed once the
archive is available:

1. Verify archive integrity and the SHA-256 manifest using the logic in
   `KAGGLE_EXPORT_RESTORE_CELL.py` before ingesting any file.
2. Ingest only the structured JSON/CSV metric receipts into
   `deliverables/verification-evidence/` — never raw images or checkpoints.
3. Regenerate `classifier-mechanism-v1.json` and the T1 classifier-impact LaTeX
   tables (`paper/tables/*.tex`) programmatically from the verified receipts.
4. Update `paper/04_results.tex` so every reported T1 delta
   (`wam_mit_intact`, `wam_mit_jpeg70`, `copy64`, `ellipse_inpaint`) matches the
   generated table verbatim.
5. Re-run `scripts/check_submission_gate.py` and confirm item 8 advances from
   `blocked` to `pass`, giving **12 pass / 0 fail / 0 blocked**.

## Why it stays blocked until then

A blocked item is not a pass and is never reported as one. The four cases measure
real classifier response under the embedded WAM contract; the numbers must come from
an actual run, not from reconstruction. The gate's pass path is already coded and
waiting: once the artifact records all four protocol cases for both models with the
ECE/Brier/margin decomposition, item 8 closes automatically.
