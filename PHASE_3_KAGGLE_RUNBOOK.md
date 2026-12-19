# Phase 3 Kaggle Runbook — C1 / C2 / C3

Updated 2026-12-16 with measured C1 + C2 results. All notebooks live in `deliverables/` in the repo. For each, upload the notebook to Kaggle, attach the dataset via **Add Input → Datasets**, set accelerator/disk, then run all cells.

---

## GPU needed? — Quick answer

| Item | GPU | Why |
|------|-----|-----|
| **C1** — multiscale edit battery + capacity sweep | **No (CPU)** | The sweep script (`sweep_bounded_capacity_validation.py`) is CPU-only. The preparation step that builds pixels is also CPU. |
| **C2** — WAM neural parity | **YES — GPU T4 x2** | The WAM model (Meta FAIR Watermark Anything) requires a GPU for embedding/detection. Also needs **Internet → On** to fetch the checkpoint and clone the upstream repo. |
| **C3** — SIIM-ISIC 2020 patient-clustered | **No (CPU)** | The SIIM bootstrap is CPU-only (bootstrap resampling + edit + verify). |

---

## C1 — Multiscale edit battery on real ISIC validation images

**Status:** ✅ **COMPLETE — user re-ran successfully.** The 15,000-row multiscale battery ran on real ISIC 2019 pixels with 0 invariant violations. The real-image capacity sweep also ran (736.8 s for 500 ops). Result zip `multiscale-edits-v3-export.zip` uploaded to Google Drive.

**Notebook:** `deliverables/kaggle_multiscale_edits_v3.ipynb`
- **Dataset:** `andrewmvd/isic-2019` (Add Input → Datasets)
- **Disk:** ≥ 4 GiB free
- **Accelerator:** CPU is sufficient
- **Cohort digest:** `COHORT_SHA256 = c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42`
- **Bundle hash:** `65901fd87839af3eb2d9ed9261db4c3c7f952de7e0df3399d2408bec33d2f30c`
- **Commit:** `4c7ebc8` (progress-print fix + bundle rebuild)

**Measured results (from `kaggle-returns-2026-12-09/m1-*`):**

| Configuration | Fine-map rate | Abstention rate | Mean pixel IoU | Evidence bytes (mean) |
|---------------|---------------|-----------------|----------------|----------------------|
| bounded289 | 0.922 | 0.138 | 0.828 | 18,620 |
| full4 | 1.000 | 0.000 | 0.850 | 524,378 |
| full8 | 1.000 | 0.000 | 0.705 | — |
| full16 | 1.000 | 0.000 | 0.526 | — |
| full32 | 1.000 | 0.000 | 0.343 | — |

**bounded289 abstention by case (500 images each):**

| Case | Answered | Abstained |
|------|----------|-----------|
| copy16 | 500 | 0 |
| copy32 | 500 | 0 |
| copy64 | 500 | 0 |
| copy80 | 0 | 500 |
| ellipse_inpaint | 306 | 194 |
| multi_patch_3x24 | 500 | 0 |

**Invariants:** 0 violations. `test_accessed: false`. Ground truth is exact decoded-RGB difference, never semantic lesion change. `ellipse_inpaint` is a surrogate for localized removal, not validated lesion removal. Validation split only; closed holdout and PH2 untouched.

**Configuration / flow:**
1. The notebook builds the prepared pixels into `PREPARATION = /kaggle/working/multiscale-edits-v3-preparation` by running `scripts/prepare_adapted_validation_v2.py --out <PREPARATION> --authorize-validation-preparation`.
2. The sweep runs via `scripts/sweep_bounded_capacity_validation.py --preparation <PREPARATION> --cohort deliverables/verification-evidence/adapted-isic2019-cohort-v1.json --out <OUT>`.
3. The multiscale battery runner (`scripts/experiment_multiscale_edits_v3.py`) executes 5 methods × 6 cases × 500 images = 15,000 rows. Prints progress every 50 images.
4. **Return:** `rows.json` + `summary.json` in the output directory.

**Runtime:** ~2–3 hours on CPU (Kaggle). Sweep alone: 736.8 s for 500 ops.

---

## C2 — WAM (Watermark Anything, MIT) parity

**Status:** ✅ **COMPLETE — user ran successfully.** WAM measurement done on real ISIC 2019 pixels. The 7-axis comparison table has been assembled at `deliverables/tables/master_7axis_comparison.csv`. Result zip `wam-mit-export.zip` uploaded to Google Drive.

**Notebook (for re-running or filling gaps):** `deliverables/kaggle_wam_mit_validation.ipynb`
- **Dataset:** `andrewmvd/isic-2019` (Add Input → Datasets)
- **Disk:** ≥ 8 GiB free
- **Accelerator:** **GPU T4 x2** (Settings → Accelerator → GPU T4 x2); **Internet → On**
- **Upstream repo:** clones `facebookresearch/watermark-anything` at pinned commit `2c08af04d037d5667c02f6ddebbda9ff04581c3e` (asserted on every run)
- **Checkpoint:** `https://dl.fbaipublicfiles.com/watermark_anything/wam_mit.pth`, SHA-256 `90ef232384e023bd63245eb0c131abd69d2afc7b8f17a71ccedceb542bf009e2`, MIT license
- **Protocol:** 32-bit message (validation index, big-endian), `scaling_w=2.0`, operator seed `2301 + idx`, 10 paper operators + 6 multiscale conditions
- **Constraint:** `OUT` must NOT nest `PREPARATION` (the runner refuses if `OUT` exists)

**Measured results (from `kaggle-returns-2026-12-09/wam-summary.json`):**

| Axis | Measure | Value |
|------|---------|-------|
| **Fidelity** | Mean PSNR | 43.34 dB |
| | Mean SSIM | 0.9783 |
| | Min PSNR | 37.23 dB |
| | Min SSIM | 0.7927 |
| **Detection** | Intact bit accuracy | 1.0000 |
| | Intact max probability (median) | 0.99997 |
| **Operating point** | Pooled pixel AUC (FPR 1%) | 0.5431 |
| | Observed FPR (1% target) | 0.008 |
| | Pooled pixel AUC (FPR 5%) | 0.5431 |
| | Observed FPR (5% target) | 0.028 |
| **Runtime** | Elapsed | 1,786 s (~30 min, GPU T4 x2) |
| **Invariants** | Violations | 0 |

**Per-operator detection AUC (500 images each):**

| Operator | Mean AUC | Family |
|----------|----------|--------|
| contrast110 | 0.634 | paper_benign |
| contrast90 | 0.587 | paper_benign |
| gaussian05 | 0.502 | paper_benign |
| jpeg70 | 0.508 | paper_benign |
| jpeg85 | 0.506 | paper_benign |
| jpeg95 | 0.502 | paper_benign |
| resize90_restore | 0.500 | paper_benign |
| local_blur32 | 0.486 | classic_surrogate |
| copy16 | 0.299 | multiscale_localised |
| copy32 | 0.112 | classic_tamper |
| copy64 | 0.014 | multiscale_localised |
| copy80 | 0.023 | multiscale_localised |
| ellipse_inpaint | 0.002 | multiscale_localised |
| multi_patch_3x24 | 0.173 | multiscale_localised |

**7-axis table:** `deliverables/tables/master_7axis_comparison.csv` — 34 rows covering C1 (13) and C2 (21) across axes: fidelity, localization, abstention, evidence, detection, operating point, tamper detection, runtime.

**Limits:** Statistical detection, not cryptographic proof. Zero sidecar bytes, nonzero pixel distortion — detached constructions are the opposite trade and must not be pooled with WAM into one ranking. Fidelity measured on this cohort, not quoted from the WAM paper. Validation-split, image-level results only. No TEST-split, PH2 or external-cohort claim, and no patient-level interval.

---

## C3 — SIIM-ISIC 2020 patient-clustered cohort

**Status:** ✅ **Protocol gaps CLOSED — notebook ready for re-run.** All six code gaps from `docs/PHASE_C_AUTHORIZATION_GATE.md` are now addressed. A previous run produced `siim-patient-bootstrap-export/` (5 configs, 5,000 images, 1,574 patients, B=2,000) but did not meet the gate-doc protocol. The notebook has been rebuilt with protocol-compliant code (commit `a619395`). The user needs to re-run with the updated notebook.

**Two-step flow (per gate doc):**

**Step 1 — Screen the external cohort (Kaggle notebook, before inference):**

**Notebook:** `deliverables/kaggle_prepare_external_isic2020.ipynb`

This is a self-contained Kaggle notebook that runs the full gate-doc screening protocol. It embeds the pHash, dHash, and hamming functions inline, so it does not depend on the repo's scripts directory being present on Kaggle.

**On Kaggle:**
1. Upload `deliverables/kaggle_prepare_external_isic2020.ipynb` to Kaggle.
2. **Attach datasets:**
   - **ISIC 2019:** `andrewmvd/isic-2019` — the notebook expects the cohort JSON at `/kaggle/input/isic-2019/adapted-isic2019-cohort-v1.json` and images at `/kaggle/input/isic-2019/train-image`. If the cohort JSON is not in the dataset, place it under `/kaggle/working/` instead.
   - **SIIM-ISIC 2020:** the competition dataset — the notebook expects `train.csv` at `/kaggle/input/siim-isic-2020/train.csv` and images at `/kaggle/input/siim-isic-2020/train`. Adjust the paths in cell 1 if your dataset structure differs.
3. **Set accelerator:** CPU is sufficient.
4. **Run all cells.** The notebook:
   1. Loads the ISIC 2019 cohort JSON (2,500 image IDs) and indexes all ISIC 2019 reference images.
   2. Loads the SIIM-ISIC 2020 `train.csv` and indexes all `ISIC_*.jpg` images.
   3. Computes pHash + dHash for all 2,500 ISIC 2019 cohort images.
   4. Excludes every SIIM image whose `image_name` matches an ISIC 2019 `image_id`.
   5. Screens SIIM images at Hamming ≤ 8; drops flagged images **and their whole `patient_id` cluster**.
   6. Applies a seeded, label-blind subsample to 5,000 images if needed.
   7. Writes `external_isic2020_manifest.json` to `/kaggle/working/` and prints its SHA-256.
5. **Download the manifest** from `/kaggle/working/external_isic2020_manifest.json`, commit it to the repo, and record its SHA-256.

*Perceptual hashing screens for likely near-duplicates; it does not prove zero image or patient overlap.*

**Alternative: CLI script (for local runs with image data):**
```
python scripts/prepare_external_isic2020.py \
    --isic2019-cohort deliverables/verification-evidence/adapted-isic2019-cohort-v1.json \
    --isic2019-images /path/to/isic2019/images \
    --siim-csv /path/to/siim/train.csv \
    --siim-images /path/to/siim/ISIC_*.jpg \
    --out deliverables/verification-evidence/external-isic2020-manifest.json \
    --subset-images 5000
```

**Step 2 — Run the notebook (Kaggle):**

**Notebook:** `deliverables/kaggle_siim_patient_bootstrap.ipynb`
- **Dataset:** SIIM-ISIC 2020 competition data — must include `train.csv` (with `patient_id`, `image_name`, `target` columns) **and** the `ISIC_*.jpg` JPEG tree. Attach both.
- **Optional input:** place the committed `external_isic2020_manifest.json` under `/kaggle/working/` or `/kaggle/input/`. If absent, the notebook falls back to a seeded label-blind subset with a prominent WARNING.
- **Disk:** ≥ 4 GiB free
- **Accelerator:** CPU is sufficient
- **Config constants (updated notebook):**
  - `BOOTSTRAP_REPLICATES = 10000` ✅ (gate-doc requirement)
  - `BOOTSTRAP_SEED = 20201127`
  - `CONFIGS = ('full4', 'full8', 'full16', 'full32', 'bounded289')`
  - `EDIT_TILES = 1024`
  - `FPR_TARGETS = (0.01, 0.05)`
  - `SUBSET_IMAGES = 5000`
- The notebook asserts that `patient_id` groups images (not unique per image) before proceeding.
- **Export:** writes `siim-patient-bootstrap-export/` (`README.md`, `intervals.json`, `manifest.json`, `records.json`). Schema upgraded to `siim-patient-bootstrap-v2` with Holm-Bonferroni results and calibration metrics.

**Protocol elements now implemented:**
1. ✅ `scripts/prepare_external_isic2020.py` created (commit `a619395`).
2. ✅ ISIC 2019 `isic_id` exclusion in the prepare script.
3. ✅ pHash + dHash screening at Hamming ≤ 8, dropping flagged images and their patient clusters.
4. ✅ Manifest written and committed **before** inference; notebook consumes it.
5. ✅ `BOOTSTRAP_REPLICATES` bumped to 10,000.
6. ✅ Holm-Bonferroni step-down correction over the five configurations. ROC-AUC/PR-AUC/ECE/Brier reported as N/A (no classifier logits in detached sidecar contract). `delta_logit_mel` reported as identically zero by construction.

**CI validation (commit `67499c5`):**

The C3 protocol is now checked automatically in CI via `.github/workflows/phase3-c3-validation.yml`, triggered on push/PR to `main` and `arena/**` branches. The workflow runs `scripts/validate_c3_protocol.py`, which performs four checks — no GPU or medical image data needed:

| Check | What it verifies |
|-------|-----------------|
| **Compile** | `prepare_external_isic2020.py` and `build_siim_patient_bootstrap_notebook.py` have valid syntax |
| **Smoke test** | The prepare script runs end-to-end on a synthetic cohort (20 ISIC 2019 images, 40 SIIM rows): ID exclusion, pHash/dHash screening, cluster dropping, seeded subsample, manifest writing, SHA-256 |
| **Notebook rebuild** | The C3 notebook rebuilds deterministically from the builder |
| **Protocol elements** | nbformat 4.5, cell count, `ast.parse` on all code cells, bundle SHA-256 match, bundle contents, and all six gate-doc protocol items |

Run locally with:
```
python scripts/validate_c3_protocol.py
```

---

## Summary

| Item | Status | GPU? | Dataset |
|------|--------|------|---------|
| **C1** | ✅ Complete — 15k rows measured, sweep ran, zip on Drive | **No** | `andrewmvd/isic-2019` |
| **C2** | ✅ Complete — 500 imgs, PSNR/SSIM/AUC, 7-axis table written | **Yes (T4 x2)** | `andrewmvd/isic-2019` |
| **C3** | ✅ Protocol gaps closed + CI validation passing — ready for re-run | **No** | SIIM-ISIC 2020 |

**Evidence directory:** `deliverables/verification-evidence/kaggle-returns-2026-12-09/` — contains `m1-summary.json`, `m1-rows.json`, `wam-summary.json`, `wam-rows.json` plus manifests and classifier-missing-cases export.

**Master table:** `deliverables/tables/master_7axis_comparison.csv` — consolidated C1 + C2 measured results, 34 rows.
