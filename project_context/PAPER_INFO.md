# Paper Information

## Paper Details

- **Title:** Evaluating Detached Integrity Proofs and Embedded Watermarks on Dermoscopic Images
- **Format:** IEEE conference (IEEEtran, two-column)
- **Pages:** 12
- **Size:** 4,047,591 bytes
- **Compiled PDF:** `paper/ieee_conference_final.pdf` (also at `paper/ieee_conference_compiled.pdf` on branch)
- **Google Drive:** `image_integrity_dermoscopic_ieee_human.pdf` (ID: `1MOCmAdIY6C2v9bCyLGmC35_1cTeLnyFK`)

## LaTeX Source

- **Main file:** `paper/ieee_conference.tex` — complete standalone IEEEtran document
- **Modules:** `paper/00_abstract.tex`, `paper/01_introduction.tex`, `paper/02_related_work.tex`, `paper/03_methods.tex`, `paper/04_results.tex`, `paper/05_limitations.tex`, `paper/06_conclusion.tex`, `paper/supplement.tex`, `paper/main.tex`
- **Bibliography:** `paper/references.bib`
- **Compile script:** `scripts/compile_paper.py` (supports ieee, acm, lncs venues)

## Figures (8 total)

### Image Figures (using official ISIC 2019 archive images)

1. **edit_operators_showcase.pdf** (933,127 B) — Edit operators on ISIC 2019 images: shows copy32, copy64, ellipse_inpaint, and multi_patch_3x24 operators applied to real ISIC 2019 dermoscopic images. Uses `ISIC_0000548.jpg` (melanoma), `ISIC_0000546.jpg` (nevus), `ISIC_0024475.jpg` (vascular lesion).

2. **localisation_maps.pdf** (1,135,755 B) — Localization maps showing tamper detection outputs on ISIC 2019 images across multiple configurations (full4, bounded289).

3. **watermark_showcase.pdf** (401,519 B) — Watermark showcase showing WAM and EditGuard embedded watermarks on ISIC 2019 images, with visual comparison of watermarked vs original.

4. **capacity_boundary.pdf** (1,158,773 B) — Capacity boundary diagram showing the bounded syndrome decoder's edit capacity boundary and abstention behavior.

### Schematic Figures

5. **contract_architecture.pdf** (50,194 B) — Five-contract architecture diagram comparing detached signed grids, bounded syndrome/Merkle, embedded WAM, DICOM PS3.15, and C2PA.

6. **bytes_vs_iou.pdf** (26,439 B) — Storage size vs localization IoU tradeoff across configurations (full4, full8, full16, full32, bounded289).

7. **capacity_latency.pdf** (33,185 B) — Capacity vs latency tradeoff showing verification time as a function of changed tile count for bounded289 and Merkle.

8. **crossover_and_paradox.pdf** (41,129 B) — Crossover and paradox diagram showing the accuracy–sensitivity paradox across classifier architectures and the crossover point where localization IoU falls below useful thresholds.

## Tables (9 total)

1. **tab:bytes** (`paper/tables/bytes.tex`) — Serialized detached-evidence size for 512×512 RGB across all configurations
2. **tab:classifier** (`paper/tables/classifier.tex`) — Deterministic operators on adapted DenseNet121 and DenseNet121-aug, 500-image validation, 16 operator rows
3. **tab:comparison** (`paper/tables/comparison.tex`) — Five-contract comparison (detached grids, bounded syndrome/Merkle, WAM, DICOM PS3.15, C2PA)
4. **tab:coverage** (`paper/tables/coverage.tex`) — Coverage and map quality on 500-image validation split (copy32, local blur, global operations)
5. **tab:editguard** (`paper/tables/editguard.tex`) — EditGuard embedded-watermark contract on 500-image validation, 10 operators
6. **tab:latency** (`paper/tables/latency.tex`) — Measured verification time for bounded289 across changed tile counts
7. **tab:merkle** (`paper/tables/merkle.tex`) — Signed Merkle manifest sizes and verification times
8. **tab:multiscale** (`paper/tables/multiscale.tex`) — Six edit conditions at five configurations (15,000 rows)
9. **tab:wam** (`paper/tables/wam.tex`) — WAM embedded watermark measurements across 15 cases

## Figure Generation Scripts

- **`scripts/build_paper_image_figures.py`** — Generates image figures (edit_operators_showcase, localisation_maps, watermark_showcase, capacity_boundary) using official ISIC 2019 images
- **`scripts/build_paper_figures.py`** — Generates schematic figures (contract_architecture, bytes_vs_iou, capacity_latency, crossover_and_paradox)
- **`scripts/build_paper_tables.py`** — Generates bytes, coverage, latency, merkle tables
- **`scripts/build_classifier_table.py`** — Generates classifier table
- **`scripts/build_editguard_table.py`** — Generates editguard table
- **`scripts/build_multiscale_wam_tables.py`** — Generates multiscale and wam tables
- **`scripts/build_method_comparison_table.py`** — Generates comparison table

## ISIC 2019 Images

Official ISIC 2019 archive images stored in `paper/figures/real_isic/`:

| File | Category | Dimensions | Size |
|---|---|---|---|
| ISIC_0000548.jpg | Melanoma | 771×750 | 24,727 B |
| ISIC_0000546.jpg | Nevus | 824×719 | 25,341 B |
| ISIC_0024475.jpg | Vascular lesion | 600×450 | 345,778 B |

Source: Official ISIC 2019 archive, retrieved from `coder12git/Diagnose` repository.

## Paper Abstract

When a medical image moves through storage or analysis pipelines, checking whether it changed and locating where it changed impose different engineering costs. This paper tested both detached cryptographic sidecars and embedded neural watermarks on 512×512 RGB dermoscopic images to see how they behave on storage overhead, verification speed, change localization, and downstream classifier outputs.

On the detached side, complete signed tile digests, a bounded signed-syndrome decoder, and a Merkle-tree baseline were compared. Across 500 ISIC 2019 validation images, the bounded configuration (bounded289) takes 18,620 bytes per image, down 96.45% from the 524,378-byte 4-pixel full-digest grid. It returns the exact same 4-pixel maps on local edits up to 289 changed tiles and refuses to output a map above that limit. Across a six-condition edit sweep (15,000 records), the refusal rule held with zero exceptions on all 2,500 audited records.

Two embedded watermarks (WAM and EditGuard) were also tested alongside common image transforms on DenseNet-121 and ResNet-50 classifiers. On the unaugmented DenseNet-121 split, JPEG q=70 dropped melanoma sensitivity from 58.9% to 39.3% while raising accuracy from 86.4% to 89.2% — an accuracy–sensitivity paradox that persists across architectures.

## Compilation

- **Engine:** latexmk with pdflatex
- **IEEE compile:** 12 pages, 0 overfull boxes
- **CI workflow:** `.github/workflows/paper-compile.yml`
- **CI commit:** PDF committed to `paper/ieee_conference_compiled.pdf` on branch
