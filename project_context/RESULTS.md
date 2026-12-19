# Results

All results are **validation/development evidence**, not TEST results.

## 1. Detached Integrity — Storage Sizes

### Serialized Evidence Size (512×512 RGB)

| Configuration | Grid / Budget | Bytes | Saving vs full4 | Observed |
|---|---|---:|---:|---|
| full4 | 4×4 px | 524,378 | +0 | yes |
| full8 | 8×8 px | 131,162 | 74.99% | yes |
| full16 | 16×16 px | 32,858 | 93.73% | yes |
| full32 | 32×32 px | 8,282 | 98.42% | yes |
| bounded64 | t=64 | 4,220 | 99.20% | wire-format only |
| bounded128 | t=128 | 8,316 | 98.41% | wire-format only |
| **bounded289** | **t=289** | **18,620** | **96.45%** | **yes** |
| bounded320 | t=320 | 20,604 | 96.07% | wire-format only |

### Merkle Manifest Sizes

| Changed tiles k | Sidecar (B) | Proof (B) | Total (B) | Verification (s) |
|---:|---:|---:|---:|---:|
| 0 | 122 | 0 | 122 | 0.024 |
| 1 | 122 | 482 | 604 | 0.040 |
| 8 | 122 | 3,856 | 3,978 | 0.154 |
| 32 | 122 | 15,424 | 15,546 | 0.541 |
| 64 | 122 | 30,848 | 30,970 | 1.081 |
| 128 | 122 | 61,696 | 61,818 | 2.143 |
| 256 | 122 | 123,392 | 123,514 | 4.208 |
| 289 | 122 | 139,298 | 139,420 | 4.731 |
| 290 | 122 | 139,780 | 139,902 | 4.693 |
| 350 | 122 | 168,700 | 168,822 | 5.716 |

The first k where Merkle total exceeds bounded289's 18,620 B is 39. The first where it exceeds full4 is 1088.

## 2. Localization — Coverage and IoU

### Copy 32×32 Block Copy

| Configuration | Maps | IoU | Extra px | Verification (s) |
|---|---:|---:|---:|---:|
| full4 | 500/500 | 0.8373 | 102,285 | 0.052 |
| full8 | 500/500 | 0.6797 | 249,405 | 0.020 |
| full16 | 500/500 | 0.4658 | 602,877 | 0.012 |
| full32 | 500/500 | 0.2641 | 1,476,349 | 0.009 |
| **bounded289** | **500/500** | **0.8373** | **102,285** | **1.091** |

### Local Blur Surrogate

| Configuration | Maps | IoU | Extra px | Verification (s) |
|---|---:|---:|---:|---:|
| full4 | 500/500 | 0.7946 | 123,461 | 0.052 |
| full8 | 500/500 | 0.6436 | 271,909 | 0.020 |
| full16 | 500/500 | 0.4409 | 624,997 | 0.012 |
| full32 | 500/500 | 0.2498 | 1,495,397 | 0.009 |
| **bounded289** | **500/500** | **0.7946** | **123,461** | **1.091** |

### Global Operations (7×500 = 3,500 records per configuration)

bounded289 abstains on all 3,500 global operation records (0/3500 maps). Grid configurations emit a map for every record and absorb the operation as false positives.

## 3. Multiscale Edit Sweep (15,000 records, 500 images, 6 conditions × 5 configs)

Zero invariant violations across all 15,000 records.

| Condition | Nominal tiles | full4 | full8 | full16 | full32 | bounded289 |
|---|---|---:|---:|---:|---:|---|
| copy16 | 16–25 | 0.725 | 0.498 | 0.279 | 0.146 | 0.725 (500/500) |
| copy32 | 64–81 | 0.841 | 0.681 | 0.475 | 0.268 | 0.841 (500/500) |
| copy64 | 256–289 | 0.916 | 0.818 | 0.664 | 0.462 | 0.916 (500/500) |
| copy80 | 400–441 | 0.928 | 0.846 | 0.715 | 0.546 | -- (0/500 abstain) |
| ellipse_inpaint | 186–401 | 0.895 | 0.786 | 0.628 | 0.432 | 0.888 (306/500) |
| multi_patch_3x24 | 92–147 | 0.792 | 0.602 | 0.392 | 0.202 | 0.792 (500/500) |

**Bounded refusal rule:** 0 of 2,500 audited records violated the rule (answer below t=289, refuse above).

## 4. WAM (Watermark-Anything) — Embedded Contract

### Fidelity (500 ISIC 2019 validation images)

| Metric | Value |
|---|---:|
| Mean PSNR | 43.34 dB |
| Min PSNR | 37.23 dB |
| Mean SSIM | 0.9783 |
| Min SSIM | 0.7927 |
| 32-bit message accuracy (intact) | 1.0000 |
| Embed time | 42.3 ms |
| Detect time | 65.7 ms |
| Total runtime (CUDA) | 1786.2 s |

### Detection — Pooled Pixel AUC

| Operating Point | AUC | Observed FPR |
|---|---:|---:|
| fpr_1pct | 0.5431 | 0.008 |
| fpr_5pct | 0.5431 | 0.028 |

Approximately chance — reported as such, with an explicit diagnostic. The pixel F1 of 0.0001 is **not** evidence that the baseline was tested and failed; the threshold is a watermark-presence threshold applied to a tamper question.

### Per-Condition Detection (15 WAM cases, 4 families)

| Case | Mean changed px | Mean AUC | 1−AUC | Mean AP |
|---|---:|---:|---:|---:|
| copy16 | 255 | 0.299 | 0.701 | 0.002 |
| local_blur32_surrogate | 1,000 | 0.486 | 0.514 | 0.007 |
| copy32 | 1,022 | 0.112 | 0.888 | 0.003 |
| copy32 (multiscale localised) | 1,023 | 0.137 | 0.863 | 0.003 |
| multi_patch_3x24 | 1,726 | 0.173 | 0.827 | 0.005 |
| ellipse_inpaint | 4,012 | 0.002 | 0.998 | 0.008 |
| copy64 | 4,094 | 0.014 | 0.986 | 0.008 |
| copy80 | 6,397 | 0.023 | 0.977 | 0.013 |
| gaussian05 | 156,337 | 0.502 | 0.498 | 0.595 |
| resize90_restore | 183,897 | 0.500 | 0.500 | 0.699 |
| jpeg95 | 251,016 | 0.502 | 0.498 | 0.957 |
| jpeg85 | 256,086 | 0.506 | 0.494 | 0.977 |
| jpeg70 | 258,991 | 0.508 | 0.492 | 0.988 |
| contrast110 | 260,955 | 0.634 | 0.366 | 0.996 |
| contrast90 | 261,933 | 0.587 | 0.413 | 0.999 |

**Note:** The upstream mask localizes where the watermark *survives*, so on edits that erased it the response is anti-correlated with the truth mask by construction. High AP on benign operations is not evidence of good localization: those edits change 150k–260k of 262,144 pixels, so a mask that fires everywhere scores highly.

## 5. EditGuard — Embedded Watermark Contract

### Fidelity (500 images)

| Metric | Value |
|---|---:|
| Mean MSE | 170.9716 |
| Mean PSNR | 29.5999 dB |
| Mean SSIM | 0.8701 |

### Detection Metrics by Case (EditGuard clean)

| Case | Map Coverage | TP | FP | FN | Pooled Precision | Pooled Recall | Pooled F1 | Pooled IoU | IoU (per-image mean) | Intact FP Rate | Tamper Detection Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| intact | 1.0 | 0 | 3616 | 0 | 0.0 | — | 0.0 | 0.0 | 0.0 (310 defined) | 0.62 | — |
| copy32 | 1.0 | 365073 | 53900 | 146419 | 0.871 | 0.714 | 0.785 | 0.646 | 0.627 | — | 0.904 |
| local_blur32 | 1.0 | 442372 | 13199 | 69021 | 0.971 | 0.865 | 0.915 | 0.843 | 0.843 | — | 1.0 |
| jpeg70 | 1.0 | 130911877 | 160123 | 0 | 0.999 | 1.0 | 0.999 | 0.999 | 0.999 | — | 1.0 |
| jpeg85 | 1.0 | 130771052 | 277680 | 23225 | 0.998 | 0.9998 | 0.999 | 0.998 | 0.998 | — | 1.0 |
| jpeg95 | 1.0 | 1338918 | 12641 | 128678185 | 0.991 | 0.010 | 0.020 | 0.010 | 0.010 | — | 1.0 |
| resize90_restore | 1.0 | 129695961 | 1376039 | 0 | 0.989 | 1.0 | 0.995 | 0.990 | 0.990 | — | 1.0 |
| contrast90 | 1.0 | 2347 | 3 | 130879950 | 0.999 | 0.000018 | 0.000036 | 0.000018 | 0.000018 | 0.946 | 0.946 |
| contrast110 | 1.0 | 6438901 | 876 | 124119261 | 1.0 | 0.049 | 0.094 | 0.049 | 0.049 | 0.61 | 0.61 |
| gaussian05 | 1.0 | 104443580 | 2036712 | 24335410 | 0.981 | 0.811 | 0.888 | 0.798 | 0.798 | — | 1.0 |

### Signed4 on EditGuard Container

| Case | TP | FP | FN | Pooled IoU | IoU (per-image mean) |
|---|---:|---:|---:|---:|---:|
| intact | 0 | 0 | 0 | — | 0.0 (0 defined) |
| copy32 | 511492 | 101276 | 0 | 0.835 | 0.839 |
| local_blur32 | 511393 | 101375 | 0 | 0.835 | 0.839 |
| jpeg70 | 130911877 | 160123 | 0 | 0.999 | 0.999 |
| jpeg85 | 130794277 | 277723 | 0 | 0.998 | 0.998 |
| jpeg95 | 130017103 | 1054897 | 0 | 0.992 | 0.992 |
| resize90_restore | 129695961 | 1376039 | 0 | 0.990 | 0.990 |
| contrast90 | 130882297 | 189703 | 0 | 0.999 | 0.999 |
| contrast110 | 130558162 | 513838 | 0 | 0.996 | 0.996 |
| gaussian05 | 128778990 | 2293010 | 0 | 0.983 | 0.983 |

Signed4 adds 524,378 bytes/image to the EditGuard-marked representation. Additional sidecar bytes per image: 524,378 B.

## 6. Classifier Impact — Multi-Architecture

### Intact Validation Performance

| Model | Accuracy | Balanced Accuracy | MEL Sensitivity |
|---|---:|---:|---:|
| DenseNet121-Base | 0.864 | 0.7440 | 0.5893 |
| DenseNet121-Aug | 0.812 | 0.7927 | 0.7679 |
| ResNet50-Aug | 0.860 | 0.7573 | 0.6250 |

### JPEG70 Impact (accuracy–sensitivity paradox)

| Model | Accuracy Δ | BA Δ (95% CI) | MEL Sensitivity Δ |
|---|---:|---:|---:|
| DenseNet121-Base | +2.80 pp | −7.01 pp [−13.04, −1.41] | −19.64 pp |
| DenseNet121-Aug | +2.40 pp | −1.77 pp [−6.80, +3.04] | −7.14 pp |
| ResNet50-Aug | +3.60 pp | −7.34 pp [−13.03, −1.87] | −21.43 pp |

### EditGuard Paired Contrasts (marked_intact vs unmarked intact)

| Model | Marked BA | Δ BA (95% CI) | Marked MEL Sens | Δ MEL Sens |
|---|---:|---:|---:|---:|
| DenseNet121-Base | 0.6460 | −9.80 pp [−16.06, −3.21] | 0.3393 | −25.00 pp |
| DenseNet121-Aug | 0.7481 | −4.46 pp [−9.15, −0.11] | 0.6786 | −8.93 pp |
| ResNet50-Aug | 0.7753 | +1.79 pp [−2.22, +6.03] | 0.6429 | +1.79 pp |

### DenseNet121-Base Full Operator Sweep

| Operator | Acc. | MEL Sens. | Margin | ΔMargin | ΔAUC | Reading |
|---|---:|---:|---:|---:|---:|---|
| JPEG q=70 | 89.2 | 39.3 | +0.442 | +0.55 | -0.041 | lost |
| Gaussian σ=0.5 | 89.6 | 50.0 | +0.225 | +0.33 | -0.010 | preserved |
| JPEG q=85 | 88.4 | 53.6 | +0.222 | +0.33 | -0.025 | lost |
| resize 90% | 88.8 | 51.8 | +0.172 | +0.28 | -0.011 | preserved |
| contrast 0.9 | 87.2 | 58.9 | +0.012 | +0.12 | -0.003 | preserved |
| JPEG q=95 | 87.0 | 60.7 | -0.048 | +0.06 | -0.001 | preserved |
| local blur | 86.6 | 58.9 | -0.107 | 0.00 | -0.001 | preserved |
| unmodified | 86.4 | 58.9 | -0.110 | -- | -- | reference |
| copy32 | 86.0 | 58.9 | -0.111 | 0.00 | -0.002 | preserved |
| contrast 1.1 | 84.8 | 62.5 | -0.181 | -0.07 | -0.003 | preserved |

### DenseNet121-Aug Additional Operators

| Operator | Acc. | MEL Sens. | Margin | ΔMargin | ΔAUC | Reading |
|---|---:|---:|---:|---:|---:|---|
| Detached (0.000 delta) | 81.2 | 76.8 | -0.638 | 0.00 | 0.000 | reference |
| WAM + JPEG q=70 | 83.6 | 62.5 | -0.266 | +0.37 | -0.020 | preserved |
| WAM watermarked | 81.6 | 71.4 | -0.521 | +0.12 | -0.002 | preserved |
| ellipse inpaint | 80.2 | 78.6 | -0.676 | -0.04 | 0.000 | preserved |
| copy64 | 78.8 | 76.8 | -0.738 | -0.10 | +0.003 | preserved |

## 7. Operator Verification Data

Tile counts and changed-pixel counts for localized edit operators (4-pixel grid):

| Operator | Tiles | Changed Pixels |
|---|---:|---:|
| copy16 | 16–25 | 255 (mean) |
| copy32 | 64–81 | 1,022 (mean) |
| copy64 | 256–289 | 4,094 (mean) |
| copy80 | 400–441 | 6,397 (mean) |
| ellipse_inpaint | 186–401 | 4,012 (mean) |
| multi_patch_3x24 | 92–147 | 1,726 (mean) |
| local_blur32_surrogate | 72 (est.) | 1,000 (mean) |

## 8. External Validation Return (Matched EditGuard)

- **Archive SHA-256:** `33ac519371e373081ae60ddd7f44ff8c55168e6fea43458c6a395297764997a9`
- **Review status:** audited_with_external_public_key
- **Images:** 500
- **Localisation rows:** 10,000
- **Diagnostic rows:** 5,000
- **Cases:** intact, copy32, local_blur32_surrogate, jpeg70, jpeg85, jpeg95, resize90_restore, contrast90, contrast110, gaussian05
- **Methods:** EditGuard clean, Signed4 on EditGuard container
- **500 Signed4 signatures** verified under externally supplied public key
- **EditGuard positive maps on 310/500 intact images** (62%)

## 9. CI Compile Results

| Venue | Body Pages | Total Pages | Ceiling | Within | Overfull Boxes |
|---|---:|---:|---:|---|---:|
| IEEE | 12 | 12 | 6 | No | 0 |
| ACM | 6 | 17 | 10 | Yes | 0 |
| LNCS | 11 | 28 | 10 | No | 0 |

All three venues compile with zero overfull boxes.
