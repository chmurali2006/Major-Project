# Major Project — Complete Project Context Package

**Date:** 2026-12-19  
**Repository:** `chmurali2006/Major-Project`  
**Branch:** `arena/d6febef3-major-project`  
**Purpose:** Complete documentation of the project's methods, results, data, and paper for any reader or reviewer.

## Contents

1. **PROJECT_OVERVIEW.md** — Executive summary, research framing, workstream map, and boundaries
2. **METHODS.md** — Technical methods: detached integrity contracts, embedded watermarks, classifiers
3. **RESULTS.md** — All measured results organized by workstream
4. **PAPER_INFO.md** — Paper details, figures, tables, and compilation info
5. **DATA_TABLES/** — All result CSV and JSON data tables
6. **PAPER_SOURCE/** — Paper LaTeX source, figure scripts, and compiled PDF

## Quick Reference

- **Paper:** IEEE conference format, 12 pages, 8 figures (4 image + 4 schematics), 9 tables
- **Dataset:** ISIC 2019 (500 validation images, 1,500 train / 500 validation split)
- **Key results:**
  - bounded289 sidecar: 18,620 B/image (96.45% saving vs full4 524,378 B)
  - WAM fidelity: PSNR 43.34 dB, SSIM 0.9783, intact bit accuracy 1.0
  - WAM pooled pixel AUC: 0.5431 (at 1% FPR operating point)
  - JPEG q=70 on DenseNet121: accuracy 86.4%→89.2%, MEL sensitivity 58.9%→39.3%
- **Compiled PDF:** `paper/ieee_conference_final.pdf` (4,047,591 bytes, 12 pages)
- **Google Drive:** `image_integrity_dermoscopic_ieee_human.pdf`

## Integrity Notes

- All results are **validation/development evidence**, not TEST results
- No confirmatory TEST result is available for the current project
- Raw medical pixels, restricted model weights, and credentials are excluded from this package
- The ISIC 2019 images used in the paper are official archive images from the ISIC 2019 dataset
