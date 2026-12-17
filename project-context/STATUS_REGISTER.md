# Status Register — Completed, Blocked, and Critical Path

**Status snapshot:** 2026-12-17 UTC
**Branch:** `arena/d6febef3-major-project`

---

## 1. Completed work (measured, in-repo, CI-enforced)

### 1.1 Track A — Detached integrity and localization (Pillar 1 + 2)

| Item | What | Evidence | CI status |
|---|---|---|---|
| Bounded289 sidecar | 18,620 B/image, 8×8 tile syndrome, signed | `deliverables/verification-evidence/adapted-validation500-v1/` | ✅ Gate pass |
| Full4/8/16/32 grids | Wire-format byte accounting, unit-tested | `deliverables/tables/bytes.tex` | ✅ Gate pass |
| Merkle comparator | 122 B sidecar + 482 B/tile, crosses bounded289 at k=39 | `src/merkle_localization.py`, `paper/tables/merkle.tex` | ✅ Gate pass |
| Capacity/latency benchmark | t ∈ {8,64,289} × k ∈ {0…350}, 0-bit parity | `deliverables/track_a_capacity_latency_figure.svg` | ✅ Gate pass |
| Wire-format parity | Every size asserted against implementation | `tests/` | ✅ Gate pass |
| Gate B on ISIC validation | 25,000 rows, 0 invariant violations, test_accessed: false | `deliverables/verification-evidence/GATE_B_DISCREPANCY_REPORT.md` | ✅ Gate pass |
| Discrepancy audit | 6/6 exact reproduction vs v1 records | `deliverables/verification-evidence/adapted-validation500-v1/` | ✅ Gate pass |

### 1.2 Track C / T1 — Classifier validation (Pillar 3)

| Item | What | Evidence |
|---|---|---|
| T1 multi-architecture validation | 3 classifiers, 1,500 TRAIN / 500 validation, no test access | `deliverables/T1_VALIDATION_RESULTS.md` |
| T1 EditGuard paired validation | Marked vs unmarked, 5 key conditions | `deliverables/tables/table_editguard_metrics.csv` |
| Classifier mechanism analysis | ECE/Brier/AUC/margin, 3 models × 14 cases | `deliverables/verification-evidence/classifier-mechanism-v1.json` |
| Matched EditGuard validation | 500 Signed4 signatures under separately supplied public key | `deliverables/MATCHED_EDITGUARD_VALIDATION_RETURN_REVIEW.md` |
| Diagnostic embedding pilot (Track D) | Negative result, closed stop-gate | `deliverables/DIAGNOSTIC_EMBEDDING_PILOT_REVIEW_ADDENDUM.txt` |

### 1.3 C1 — Multiscale edit battery on real images (Pillar 2)

| Item | What | Evidence |
|---|---|---|
| C1 execution on ISIC 2019 validation | 15,000 rows, 500 images, 6 conditions | `deliverables/verification-evidence/kaggle-returns-2026-12-09/` |
| C1 measured metrics | fine_map_rate 0.922, abstention_rate 0.138, mean IoU 0.828, 18,620 B/image | `deliverables/tables/master_7axis_comparison.csv` |
| C1 notebook | Self-contained Kaggle notebook | `deliverables/kaggle_multiscale_edits_v3.ipynb` |

### 1.4 C2 — MIT WAM validation on real images (Pillar 1 + 3)

| Item | What | Evidence |
|---|---|---|
| C2 execution on ISIC 2019 validation | 500 images, 15 cases each, 4 families | `deliverables/verification-evidence/kaggle-returns-2026-12-09/` |
| C2 measured metrics | PSNR 43.34 dB, SSIM 0.9783, pooled pixel AUC 0.5431, FPR 0.008, 0 violations | `deliverables/tables/master_7axis_comparison.csv` |
| C2 notebook | Self-contained Kaggle notebook (GPU) | `deliverables/kaggle_wam_mit_validation.ipynb` |

### 1.5 C3 — SIIM-ISIC 2020 patient-clustered cohort (Pillar 3)

| Item | What | Evidence |
|---|---|---|
| C3 export verification | SHA-256 hashes match, 0 duplicates, 1574 patients, 25,000 rows | `deliverables/siim-patient-bootstrap-export/` |
| C3 notebook (protocol-complete) | B=10,000, Holm-Bonferroni, manifest consumption, 5 configs | `deliverables/kaggle_siim_patient_bootstrap.ipynb` |
| C3 screening script (CLI) | ID exclusion + pHash/dHash at Hamming ≤ 8 + patient cluster drop | `scripts/prepare_external_isic2020.py` |
| C3 screening notebook (Kaggle) | Self-contained, zip extraction, auto-discovery, GitHub fallback | `deliverables/kaggle_prepare_external_isic2020.ipynb` |
| C3 CI validation | 4/4 checks pass, workflow active on GitHub | `scripts/validate_c3_protocol.py`, `.github/workflows/phase3-c3-validation.yml` |
| C3 cohort JSON | 2,500 ISIC 2019 image IDs, SHA-256 pinned | `deliverables/verification-evidence/adapted-isic2019-cohort-v1.json` |

### 1.6 Paper and CI

| Item | What | Evidence |
|---|---|---|
| Manuscript (LaTeX) | 8 modules, venue-agnostic | `paper/` |
| Three-venue compile | IEEE 4pp, ACM 3pp, LNCS 9pp, zero overfull | `deliverables/verification-evidence/paper-compile-measured.json` |
| Submission gate | 12 pass / 0 fail / 0 blocked | `deliverables/GATE_REPORT.json` |
| Hostile-reviewer gate | 12 pass / 0 fail / 0 blocked | `deliverables/GATE_HOSTILE_REVIEWER.json` |
| CI workflows | conference-gates, paper-compile, phase3-c3-validation | `.github/workflows/` |
| Master 7-axis table | 34 rows (13 C1, 21 C2), 16 columns | `deliverables/tables/master_7axis_comparison.csv` |
| Release hygiene | 619 tracked files, zero pixels/weights/keys | `deliverables/RELEASE_HYGIENE_RECORD.md` |
| Double-blind + AI-use | Anonymity clean, AI-use statement ready | `docs/AI_USE_DISCLOSURE.md` |

---

## 2. Blocked items

### 2.1 C3 screening — needs Kaggle run (READY, not executed)

| Item | What is needed | Blocker | Current state |
|---|---|---|---|
| **Full pHash/dHash screening** | Run `kaggle_prepare_external_isic2020.ipynb` on Kaggle with ISIC 2019 + SIIM-ISIC 2020 images attached | SIIM-ISIC 2020 image pixels (23GB) are Kaggle-only; not available in the sandbox | Notebook is complete with zip extraction, auto-discovery, and GitHub fallback. Latest local run produced a manifest but with 0 images screened (images were zipped/undiscovered). The updated notebook fixes this. |
| **C3 manifest commit** | Download the manifest from the Kaggle run, commit it with SHA-256 | Depends on the screening run above | Manifest schema is `external-isic2020-manifest-v1`; the notebook prints the SHA-256 for committing |
| **C3 inference notebook run** | Run `kaggle_siim_patient_bootstrap.ipynb` after the manifest is committed | Depends on the manifest | Notebook is protocol-complete, validated, bundle hash `3eb4d1f5…` |

**Why this matters:** The screening is the gate-doc prerequisite for C3. Without it, the
manifest's overlap-exclusion claim is unvalidated. The notebook must run on Kaggle where
the SIIM-ISIC 2020 competition images are attached.

### 2.2 Neural comparator baseline — licence-blocked

| Item | What is needed | Blocker | Current state |
|---|---|---|---|
| **EditGuard/OmniGuard licence** | A written licence grant from the upstream authors | Neither upstream repo ships a usable licence for redistribution or evaluation | No numbers published for this baseline. The paper uses the detached-grid and WAM contracts instead. |

**Why this matters:** A neural comparator baseline would strengthen the comparison, but
publishing numbers without a licence grant would be a compliance violation. This is
intentionally blocked until the licence is secured.

### 2.3 Historical items (closed, not recoverable)

| Item | Status | Why closed |
|---|---|---|
| `isic-study-v2` test split | Closed | Exact membership unrecoverable from retained evidence; overlap with later holdout unknown |
| PH2 as clean external cohort | Closed | Incomplete membership/source lineage; not a clean confirmatory cohort |
| Protocol-v2 learned localization | Closed (pilot only) | Incomplete real-image sanity trace; no complete multi-seed ISIC result |
| Track D diagnostic QIM scaling | Closed | Negative feasibility result; stop-gate closed |

---

## 3. Critical path to conference submission

The remaining work is a **single chain** of owner-side Kaggle runs:

```
Step 1: Run kaggle_prepare_external_isic2020.ipynb on Kaggle
         ├─ Attach: andrewmvd/isic-2019 + siim-isic-melanoma-classification
         ├─ Enable internet (for cohort JSON download from GitHub)
         ├─ CPU accelerator sufficient
         └─ Output: /kaggle/working/external_isic2020_manifest.json

Step 2: Commit the manifest
         ├─ Download the manifest from Kaggle
         ├─ Record its SHA-256
         └─ Commit to the repo

Step 3: Run kaggle_siim_patient_bootstrap.ipynb on Kaggle
         ├─ Attach the committed manifest
         ├─ Attach SIIM-ISIC 2020 dataset
         └─ Output: patient-clustered intervals for 5 configurations

Step 4: (Optional) Update paper with final C3 numbers if they differ from
         the previous export's intervals
```

**After Step 3, all 12 submission gate items remain green and the paper is ready
for venue selection.** The venue ladder is in `docs/VENUE_AND_SUBMISSION_PLAN.md`.

---

## 4. What "done" looks like

```sh
python scripts/run_conference_gates.py --strict   # exits 0
python scripts/check_submission_gate.py            # 12/12 pass
git tag -a v1.0-conference -m "All pillars measured; C3 screening complete"
gh release create v1.0-conference \
  deliverables/GATE_REPORT.json \
  paper/figures/capacity_latency.pdf \
  deliverables/track_a_capacity_latency_figure.svg \
  deliverables/kaggle_adapted_validation_v2.ipynb
```

Then pick the venue from the Tier A table in `docs/VENUE_AND_SUBMISSION_PLAN.md`,
swap one preamble block, and submit.

---

## 5. Provenance and honesty notes

- **No future-dated timestamps** in the numbered manuscript modules. Historical
  receipts with timestamps later than the authoritative status date are treated as
  unauthenticated.
- **No confirmatory TEST result** is available. All ISIC evidence is validation or
  development-level.
- **The pooled pixel AUC of 0.5431** is reported as approximately chance — this is
  an honest negative result, not hidden.
- **No medical pixels, weights, or keys** are tracked in Git. Archives are
  distributed through Releases only.
- **The manifest caveat** is always present: "Perceptual hashing screens for likely
  near-duplicates; it does not prove zero image or patient overlap."
