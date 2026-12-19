# Methods

## 1. Detached Integrity Contracts

### 1.1 Signed Tile Grids (Full4–Full32)

Complete signed digests over a tile grid at 4×4, 8×8, 16×16, or 32×32 pixel resolution. Each tile's hash is signed and stored in a sidecar. Any re-encoding of any pixel breaks the signature. Provides exact-bit verification and tile-granular localization.

**Serialized sizes (512×512 RGB):**
- full4 (4×4 px): 524,378 B
- full8 (8×8 px): 131,162 B
- full16 (16×16 px): 32,858 B
- full32 (32×32 px): 8,282 B

### 1.2 Bounded Signed-Syndrome Decoder (bounded289)

A bounded construction that transmits a fixed-cost syndrome of 289 tiles. Provides exact-bit verification for local edits up to 289 changed tiles and **refuses to output a map** above that limit. The refusal rule is deterministic: above the budget, the decoder abstains rather than producing a potentially wrong map.

**Serialized size:** 18,620 B per image (96.45% saving vs full4)

**Key property:** The bounded decoder produces byte-identical packets and bit-identical verdicts and maps to the full4 grid for all edits within budget. At k=290 (just above budget), it abstains. This was verified across 15,000 records with zero invariant violations.

### 1.3 Merkle Tree Baseline

A signed Merkle manifest with a fixed 122 B sidecar plus 482 B of proof per changed tile. Total size grows linearly with the number of changed tiles. Used as a comparison baseline for the bounded construction.

**Verification times (median of 3, one CPU):**
- k=0: 0.024 s, k=1: 0.040 s, k=8: 0.154 s, k=32: 0.541 s, k=64: 1.081 s
- k=128: 2.143 s, k=256: 4.208 s, k=289: 4.731 s, k=350: 5.716 s

## 2. Embedded Watermarks

### 2.1 WAM (Watermark-Anything Model)

The MIT-licensed watermark-anything checkpoint measured under the embedded contract. Modifies pixels to embed a 32-bit message. Zero sidecar bytes, but nonzero pixel distortion is the cost.

**Fidelity on 500 ISIC 2019 validation images:**
- Mean PSNR: 43.34 dB (min 37.23 dB)
- Mean SSIM: 0.9783 (min 0.7927)
- 32-bit message accuracy: 1.0000 (intact bit accuracy)
- Embed time: 42.3 ms, Detect time: 65.7 ms
- Runtime: 1786.2 seconds total on CUDA

**Detection:** Pooled pixel AUC at 1% FPR operating point: 0.5431 (approximately chance, reported as such). The mask localizes where the watermark *survives*, so on edits that erased it, the response is anti-correlated with the truth mask by construction.

### 2.2 EditGuard

An embedded watermark contract measured on the same 500-image validation split. The upstream checkpoint ships no root license for redistribution; the paper reports returned-record measurements only and redistributes neither code nor weights.

**Fidelity (500 images):**
- Mean MSE: 170.9716
- Mean PSNR: 29.5999 dB
- Mean SSIM: 0.8701
- Checkpoint SHA-256: `b967b91b94a464ab73f82db63a57ee818e6fc5d99d7ae6aa094a1777cac977d5`

## 3. Classifier Study

### 3.1 Architectures

Three classifiers evaluated on the fixed 1,500 TRAIN / 500 validation ISIC 2019 cohort:

| Model | Accuracy | Balanced Accuracy | MEL Sensitivity |
|---|---:|---:|---:|
| DenseNet121-Base | 0.864 | 0.7440 | 0.5893 |
| DenseNet121-Aug | 0.812 | 0.7927 | 0.7679 |
| ResNet50-Aug | 0.860 | 0.7573 | 0.6250 |

Both augmented models clear the validation BA criterion (>0.75). ImageNet initialization, 20 epochs, batch size 8 with accumulation 2, TRAIN-only geometric/color augmentation. Checkpoint selection used validation balanced accuracy.

### 3.2 Operators

Ten deterministic operators applied to validation images:

1. **intact** — no modification
2. **copy32** — 32×32 pixel block copy (64–81 tiles on 4-px grid)
3. **local_blur32_surrogate** — local blur surrogate
4. **jpeg70** — JPEG quality 70
5. **jpeg85** — JPEG quality 85
6. **jpeg95** — JPEG quality 95
7. **resize90_restore** — resize to 90% then restore
8. **contrast90** — contrast 0.9
9. **contrast110** — contrast 1.1
10. **gaussian05** — Gaussian blur σ=0.5

Additional localized edit operators (classifier study only, not detector study):
- **copy16** — 16×16 pixel block copy
- **copy64** — 64×64 pixel block copy
- **copy80** — 80×80 pixel block copy
- **ellipse_inpaint** — elliptical inpainting
- **multi_patch_3x24** — multi-patch 3×24 edit

### 3.3 EditGuard Paired Contrasts

Three contrast conditions per operator:
- **operator_without_embedding:** operator applied to original image
- **embedding_given_operator:** same operator applied to watermarked image
- **total_embedding_plus_operator:** combined effect

## 4. Five-Contract Comparison

| Contract | Pixel Distortion | Localization | Evidence Overhead | Transform Survival | Classifier Impact |
|---|---|---|---|---|---|
| Detached signed grids (Full4–Full32) | zero | tile-granular (4²–32² px) | 524,378–8,282 B | exact-bit only | no pixel change |
| Bounded syndrome / Merkle | zero | tile-granular; Merkle exact for any k, bounded fixed-cost | 18,620 B fixed | exact-bit; abstention past budget | no pixel change |
| Embedded WAM | nonzero | region-wise localisation head | zero sidecar bytes | survives benign transforms; statistical | embedding perturbs classifier outputs (measured) |
| DICOM PS3.15 Annex C | zero | object-level | signature bytes | exact-bit; profile-dependent trust | no pixel change |
| C2PA provenance manifest | zero | edit/signer-chain level | manifest bytes; grows with chain | transform-tolerant provenance | no pixel change |

## 5. Data and Provenance

- **Dataset:** ISIC 2019 (andrewmvd/isic-2019 on Kaggle)
- **Split:** 1,500 TRAIN / 500 validation, fixed adapted cohort
- **Cohort manifest SHA-256:** `c524a43fce2951dbd68514a94d60610a8daa4f88fd40b8b93c53ee1f03f5aa42`
- **T1 run:** External Kaggle run, `test_accessed: false`
- **MEL class:** 56 of 500 validation images
- **Image size:** 512×512 RGB
