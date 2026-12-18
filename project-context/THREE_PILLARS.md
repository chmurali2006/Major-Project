# Three Pillars — Complete Work Map

**Status snapshot:** 2026-12-17 UTC

The project is organised around three distinct research contracts in dermoscopic-image
integrity. They are **not** one validated end-to-end system, and their numbers must
not be pooled into a single benchmark. Each pillar answers a different question with
different evidence.

---

## Pillar 1: Protection

**Question:** How is image content marked, signed, or watermarked to enable later
integrity verification?

Protection methods embed or attach evidence that a later verification step can check.
They differ in whether they alter pixels, whether they localise changes, and what
external trust they require.

### Methods implemented and measured

| Method | Mechanism | Alters pixels? | Localises? | Evidence |
|---|---|---|---|---|
| **Signed tile grids (Merkle)** | Detached sidecar: 122 B + 482 B/tile. A Merkle tree over tile hashes, signed with Ed25519. | No | Failed tiles | `deliverables/tables/merkle.tex`, `src/merkle_localization.py` |
| **Bounded syndrome grids** | Detached sidecar: 18,620 B/image at t=289. Linear-algebra syndrome over 8×8 tiles, signed. | No | Failed 8×8 tiles | `deliverables/verification-evidence/adapted-validation500-v1/` |
| **Full4/8/16/32 grids** | Detached sidecars at different tile counts. Full4: 524,378 B; Full32: 8,282 B. | No | Failed tiles | `deliverables/tables/bytes.tex` |
| **EditGuard watermark** | Fragile watermark embedded in pixels. Marking fidelity: PSNR 29.5999 dB, SSIM 0.8701, mean MSE 170.9716. | Yes | Failed 8×8 blocks | `deliverables/MATCHED_EDITGUARD_VALIDATION_RETURN_REVIEW.md` |
| **WAM (Watermark Adaptive Modulation)** | Embedded watermark with adaptive modulation. Measured PSNR 43.34 dB, SSIM 0.9783. | Yes | No map | `deliverables/verification-evidence/kaggle-returns-2026-12-09/` |
| **Protocol-v2 RGB-HMAC** | Separate fragile per-block RGB-HMAC protocol with learned-localization attempt. | Yes | Failed blocks | `PROTOCOL_V2.md`, `notebooks/keyswm_isic2019.ipynb` |

### Key measured results (Pillar 1)

- **Bounded289 sidecar**: 18,620 B/image vs Full4 524,378 B — **96.45% less storage**.
- **Merkle comparator**: 122 B sidecar + 482 B per changed tile, crosses bounded289
  at k=39 changed tiles (Table 4, Section 4.6).
- **Wire-format accounting**: Every byte size is asserted by a unit test against the
  implementation. `paper/tables/bytes.tex` is generated from measured values.
- **EditGuard marking fidelity**: PSNR 29.5999 dB, SSIM 0.8701, mean MSE 170.9716
  across 500 images.
- **WAM fidelity**: PSNR 43.34 dB, SSIM 0.9783 — a separate embedded contract, never
  pooled with detached-grid numbers.

### What this pillar does NOT claim

- Signatures and watermarks are **not** a deployed PKI or production security system.
  They require trusted key distribution, version identifiers, and external freshness
  workflows. Invalid/missing evidence means `CANNOT_AUTHENTICATE`, not an invented map.
- Integrity failure does not prove malicious intent.
- WAM and EditGuard are comparison strands, not endorsed as superior to detached grids.

---

## Pillar 2: Detection

**Question:** Where are changes indicated, at what map resolution and coverage, with
what false positives and storage cost?

Detection is the localization step: given protected content, identify where alterations
occurred and report the map quality.

### Methods implemented and measured

| Method | What it detects | Resolution | Key result | Evidence |
|---|---|---|---|---|
| **Track A: bounded289 localization** | Copy, blur, and JPEG70 edits | 8×8 tiles | Copy IoU 0.837, blur IoU 0.795; 0/3,500 global-operation rows | `deliverables/verification-evidence/adapted-validation500-v1/` |
| **Track A: Full4/8/16/32** | Same edit types at different tile counts | 8×8 to 32×32 | Copy32 IoU 0.4658, blur32 0.2641 (coarse grid dominated by bounded289) | `deliverables/tables/` |
| **Multiscale edit battery (C1)** | copy32, copy64, copy80, ellipse, blur, JPEG | Tile bands | 15,000 rows, 500 images, 6 conditions, 0 abstention breaks in 2,500 audited rows; ellipse straddle 306/500 answered | `deliverables/verification-evidence/kaggle-returns-2026-12-09/` |
| **Merkle comparator** | Tile-level changes | Per-tile | Crosses bounded289 at k=39; 122 B sidecar + 482 B/tile | `src/merkle_localization.py`, `scripts/benchmark_merkle_comparator.py` |
| **Capacity/latency benchmark** | Packet/verdict parity across budgets | Synthetic | t ∈ {8,64,289} × k ∈ {0…350}; 0-bit parity; capacity phase transition measured | `deliverables/track_a_capacity_latency_figure.svg` |

### Key measured results (Pillar 2)

- **C1 (multiscale edits on real ISIC 2019 validation pixels)**:
  - fine_map_rate 0.922, abstention_rate 0.138, mean IoU 0.828
  - evidence bytes 18,620 per image
  - Executed 2026-12-09 on Kaggle, 15,000 rows, 0 violations

- **Capacity phase transition**: Measured across the full budget range
  (`deliverables/track_a_capacity_latency_figure.svg`, `bounded-acceleration-benchmark-v2.json`).

- **Discrepancy audit**: 6/6 exact reproduction of IoU and extra-pixel counts vs the
  v1 returned records; 0 unexplained discrepancies.

### What this pillar does NOT claim

- Expanded tile maps are **not** pixel-exact. They indicate which tiles failed, not
  exact pixel-level boundaries.
- Transformations were audited from returned records but **not** replayed from source
  pixels in the local environment.
- The 500-image ISIC holdout is validation/development evidence, not a confirmatory
  TEST split. No test data was accessed.

---

## Pillar 3: Diagnosis Safety

**Question:** How do markings and edits alter a frozen classifier's outputs? Are
patient-level confidence intervals honest and correctly clustered?

This pillar evaluates the impact of protection and detection mechanisms on the
downstream diagnostic model, and validates that integrity claims do not compromise
classifier safety or produce false confidence.

### Methods implemented and measured

| Method | What it measures | Key result | Evidence |
|---|---|---|---|
| **T1: multi-architecture classifier validation** | Effect of standard operators (JPEG70, etc.) on three classifiers | DenseNet-Aug BA 0.7927; ResNet-Aug BA 0.7573; JPEG70 paradox: accuracy rose but MEL sensitivity dropped 19.64–21.43 pp | `deliverables/T1_VALIDATION_RESULTS.md`, `deliverables/tables/` |
| **T1: EditGuard paired validation** | Marked vs unmarked intact for each model | DenseNet base ΔBA −9.80 pp [−16.06,−3.21]; DenseNet-Aug −4.46 pp; ResNet-Aug +1.79 pp | `deliverables/tables/table_editguard_metrics.csv` |
| **Classifier mechanism analysis** | ECE, Brier, AUC, margin decomposition | Present for 3 models over 14 cases including all 4 protocol cases | `deliverables/verification-evidence/classifier-mechanism-v1.json` |
| **C2: MIT WAM diagnostic impact** | Effect of WAM marking on classifier outputs | PSNR 43.34 dB, pooled pixel AUC 0.5431 (~chance), FPR 0.008 (1% target), 0 violations | `deliverables/verification-evidence/kaggle-returns-2026-12-09/` |
| **C3: SIIM-ISIC 2020 patient-clustered bootstrap** | External-cohort intervals clustered by patient_id | 1574 patients, 5000 images; B=10,000 replicates; Holm-Bonferroni correction | `deliverables/siim-patient-bootstrap-export/`, `deliverables/kaggle_siim_patient_bootstrap.ipynb` |
| **Track D: diagnostic-constrained QIM** | Whether diagnostic-aware watermarking helps class decisions | Negative result: one corrected MEL example raised MSE 0.0764→5.8181; no class-decision benefit; closed | `deliverables/DIAGNOSTIC_EMBEDDING_PILOT_REVIEW_ADDENDUM.txt` |

### Key measured results (Pillar 3)

- **C2 (WAM on real ISIC 2019 validation pixels)**: PSNR 43.34 dB, SSIM 0.9783,
  pooled pixel AUC 0.5431 (reported as approximately chance with explicit diagnosis),
  FPR 0.008 against a 1% target, runtime 1786s on T4×2 GPU, 0 violations.
  Executed 2026-12-09 on Kaggle.

- **C3 (SIIM-ISIC 2020 external cohort)**: The screening step has been executed
  on Kaggle. 33,126 SIIM-ISIC 2020 images were screened against all 2,500 ISIC 2019
  reference hashes at Hamming ≤ 8 (pHash + dHash). 26,693 images were flagged and
  1,978 patient clusters dropped, leaving 279 images / 78 patients (prevalence
  0.1111). The C3 inference export was validated: 5,000 images, 1,574 patients,
  B=10,000 patient-clustered bootstrap replicates, Holm-Bonferroni correction over
  five configurations. full4/bounded289 tile_precision 0.8345, patient CI
  [0.8330, 0.8361]. **Note:** the export used the fallback seeded subset
  (`external_manifest_used: false`); the screening manifest is now committed and
  a protocol-compliant re-run is optional.

- **The JPEG70 paradox** (T1): JPEG compression at quality 70 **raised** accuracy
  but **reduced** melanoma sensitivity for all three architectures. This is a
  measured, architecture-dependent finding, not a clinical harm claim.

### What this pillar does NOT claim

- Classifier changes do **not** establish clinical harm or mechanism.
- T1 results are **validation-only**; no TEST data was accessed. Validation
  participated in checkpoint selection.
- The pooled pixel AUC of 0.5431 is reported as approximately chance — this is an
  honest negative result, not a failure to hide.
- No clinical benefit, patient-level independence, or production deployment is claimed.

---

## Cross-pillar integrity

The three pillars are connected but kept distinct:

- **Protection** produces the evidence (sidecars, watermarks) that **Detection**
  reads to localise changes.
- **Detection** produces the change maps that **Diagnosis Safety** evaluates for
  impact on classifier outputs.
- No number from one pillar is averaged with a number from another. Each contract
  has its own evidence level, scope, and limitations.

## Cross-references

- Master context: [`../PROJECT_CONTEXT_MASTER.md`](../PROJECT_CONTEXT_MASTER.md)
- Readiness matrix: [`../docs/CONFERENCE_READINESS.md`](../docs/CONFERENCE_READINESS.md)
- Kaggle runbook: [`../PHASE_3_KAGGLE_RUNBOOK.md`](../PHASE_3_KAGGLE_RUNBOOK.md)
- Gate doc: [`../docs/PHASE_C_AUTHORIZATION_GATE.md`](../docs/PHASE_C_AUTHORIZATION_GATE.md)
- Manuscript: [`../paper/`](../paper/)
- Master comparison table: [`../deliverables/tables/master_7axis_comparison.csv`](../deliverables/tables/master_7axis_comparison.csv)
