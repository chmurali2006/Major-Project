# Project Overview

## Research Framing

An evidence-bounded comparison of **integrity, localization, and diagnostic-model impact** under specified image changes on dermoscopic images.

Three distinct contracts are kept separate:

1. **Integrity:** Does decoded content match trusted evidence?
2. **Localization:** Where are changes indicated, at what map resolution/coverage, with what false positives and cost?
3. **Classifier impact:** How do specified operations or marking alter a frozen research classifier's outputs?

**Hard boundaries:** No claim of a new clinically reliable method, clinical benefit/safety, patient-level independence, production deployment, DICOM compliance, SOTA, novelty, or universal robustness. Integrity failure does not prove malicious intent. Classifier changes do not establish clinical harm or mechanism.

## Workstream Map

| Workstream | Current Evidence | Appropriate Interpretation / Limit |
|---|---|---|
| **Track A: detached integrity/localization** | 500-image validation receipts; 15,000 records. bounded289 sidecar 18,620 B/image vs Full4 524,378 B (96.45% less). Copy/blur IoU: bounded289 0.837/0.795; Full4 0.837/0.795; Full8 0.680/0.644. | Protocol-specific storage/coverage/latency tradeoff. Returned records were audited; transformations were not replayed from source pixels in this environment. Not a universal optimum or deployed PKI claim. |
| **Track C: original frozen DenseNet impact** | 500 validation images × 12 cases (6,000 rows). JPEG70: accuracy 86.4%→89.2%, MEL sensitivity 33/56 (58.93%)→22/56 (39.29%), BA 74.40%→67.39% (−7.006 pp). | One validation-selected adapted DenseNet and specified operators, not a clinical model or embedding-effect study. |
| **T1: multi-architecture classifier validation** | Shared 1,500 TRAIN / 500 validation cohort; 30 standard operator rows and 48 EditGuard contrast rows. Intact BA / MEL sensitivity: Base .7440/.5893; DenseNet-Aug .7927/.7679; ResNet-Aug .7573/.6250. Under JPEG70 accuracy rose +2.80/+2.40/+3.60 pp, MEL sensitivity shifted −19.64/−7.14/−21.43 pp. | Paradox persists. Severity is architecture-dependent; attenuation appears for DenseNet-Aug but not ResNet-Aug. No test access, clinical interpretation, or independent replication. |
| **T1 EditGuard paired validation** | marked_intact vs each model's unmarked intact: DenseNet base ΔBA −9.80 pp, ΔMEL sens −25.00 pp; DenseNet-Aug −4.46, −8.93 pp; ResNet-Aug +1.79, +1.79 pp. Fidelity: MSE 170.9716, PSNR 29.5999 dB, SSIM .8701. | Architecture-specific validation contrasts. Not evidence of clinical benefit or harm. |
| **Separate matched EditGuard + DenseNet validation** | 500 images, 10,000 localisation rows, 5,000 diagnostic rows, 500 Signed4 signatures verified under externally supplied public key. EditGuard had positive maps on 310/500 intact images (62%). | Receipt and signature consistency only; no original-pixel/model replay, issuer identity proof, or equal-storage comparison. |
| **Track D: diagnostic-constrained QIM** | 12-image guide-TRAIN feasibility return (10 nonMEL/2 MEL), 72 rows. One corrected MEL example increased MSE .0764→5.8181; no class-decision benefit; JPEG70 payload BER ~50%. | Unchanged candidate's small feasibility stop-gate is closed. Do not scale unchanged design or generalize failure. |
| **Protocol-v2 RGB-HMAC** | Separate fragile per-block RGB-HMAC protocol, tests, synthetic TRAIN-only diagnostic (7 examples), incomplete real-image sanity trace (4/12 receipts). | Not T1. No complete multi-seed ISIC learned-localization result. Synthetic metrics are not ISIC results. |

## Executive Status

The project is a set of related but distinct research/engineering strands in dermoscopic-image integrity, tamper localization, and classifier impact. They do **not** form one validated end-to-end system and their row counts or scores must not be pooled into one benchmark.

**Completed T1:** Three classifiers (DenseNet121-Base, DenseNet121-Aug, ResNet50-Aug) were evaluated on the fixed 1,500 TRAIN / 500 validation cohort. The augmented classifiers reached validation BA 0.7927 and 0.7573. JPEG70 raised accuracy but reduced MEL sensitivity for all three architectures. This is validation/development evidence; no TEST access was part of it.

**No confirmatory TEST result is available for the current project.** A historical `isic-study-v2` run receipt reports 1,000 test items were evaluated, but exact membership is unrecoverable. The later 500-image holdout is non-confirmatory development evidence, closed to further outcome analysis.

## Conference-Readiness State

All five review defects have been resolved and the full CI suite passes. The manuscript is folded into the verified 2026-12-09 WAM re-run and recompiled in CI.

**Five-defect resolution:**
1. All four `paper/figures/*.pdf` regenerated via matplotlib with zero clipping/overlap
2. `paper/tables/classifier.tex` extended to 16 operator rows with WAM/copy64/ellipse additional operators and footnote legends
3. Cross-references in `paper/05_limitations.tex` corrected
4. EditGuard checkpoint Drive link removed from `DRIVE_FILES.md`, all gate JSON paths normalized
5. Drive context folder deduplicated and refreshed

**EditGuard comparison added:** Section in `paper/04_results.tex` and `paper/tables/editguard.tex` report the EditGuard embedded-watermark contract on the same 500-image validation split and ten operators.

**CI status:** All five conference gates pass. All three venues compile with zero overfull boxes and within page ceilings (IEEE body 12 pp, ACM body 6 pp, LNCS body 11 pp).

## Provenance

- **Cohort manifest SHA-256:** `c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42`
- **T1 classifier module SHA-256:** `510b94df1e79ce1d894ed9643edf3d89c78b95aed84af190633a6a167ee8d587`
- **EditGuard checkpoint SHA-256:** `b967b91b94a464ab73f82db63a57ee818e6fc5d99d7ae6aa094a1777cac977d5`
- **Matched EditGuard archive SHA-256:** `33ac519371e373081ae60ddd7f44ff8c55168e6fea43458c6a395297764997a9`
- **Kaggle return source archives:** M1 `615ab666f61a310bee31744a2dbf0732905b3b9d876917f3b9ae4849c12886ff`, WAM `8ee4cb4c6a9f8d38cb0f4601302b87675db1ccdd5433cde7ef998b5b739e2079`

## ISIC 2019 Images Used in Paper

Three official ISIC 2019 archive images used in the paper's image figures:

| File | Category | Dimensions | Size |
|---|---|---|---|
| `ISIC_0000548.jpg` | Melanoma | 771×750 | 24,727 B |
| `ISIC_0000546.jpg` | Nevus | 824×719 | 25,341 B |
| `ISIC_0024475.jpg` | Vascular lesion | 600×450 | 345,778 B |

Source: Official ISIC 2019 archive, retrieved from `coder12git/Diagnose` repository.

## Safe Current Actions and Hard Boundaries

- T1 results are validation-only and must never be labelled TEST results
- The 500-image holdout is closed to further performance analysis
- PH2 is not clean confirmation by default
- Do not construct a substitute membership manifest and claim it is historical
- Before any confirmatory study: obtain a new authorized cohort, audit source identity, prespecify metrics/thresholds, and freeze artifacts before outcome access
- Keep raw medical pixels, restricted model weights, credentials, and private keys out of public/package uploads
