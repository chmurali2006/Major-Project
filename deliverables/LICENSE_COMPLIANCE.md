# License compliance and third-party attribution

**Status:** audited for this repository snapshot. This file is a factual record,
not legal advice. Verify each item again before a public release or submission.

**Repository license:** MIT (see [`../LICENSE`](../LICENSE)). The MIT license
covers only code, documentation and synthetic numerical summaries authored in
this repository.

---

## 1. ISIC 2019 — dermoscopic training/validation images

| Field | Value |
|---|---|
| Dataset | ISIC 2019 Challenge — Skin Lesion Classification (training set, 25,331 dermoscopic images) |
| Landing page | https://challenge.isic-archive.com/data/#2019 |
| License | **CC BY-NC 4.0** (Creative Commons Attribution-NonCommercial 4.0 International) |
| License text | https://creativecommons.org/licenses/by-nc/4.0/legalcode |
| DOI (referenced by the challenge) | https://doi.org/10.34970/2020-ds01 |

**Attribution (required by CC BY-NC 4.0):** the ISIC 2019 training data are made
available by the International Skin Imaging Collaboration (ISIC), with
contributions from:

* **Hospital Clínic de Barcelona** (Spain)
* **Medical University of Vienna** (Austria)
* **Memorial Sloan Kettering Cancer Center (MSK)** (USA)
* **Melanoma Institute Australia (MIA)** (Australia)
* **The University of Queensland (UQ)** (Australia)
* **University of Athens** (Greece)

**How this repository complies:**

* No ISIC image, crop, mask or pixel-derived array is tracked in Git. The
  cohort manifest lists `image_id` values and resized-image SHA-256 digests only;
  it contains no pixel data. See `scripts/check_release_hygiene.py`.
* The validated pipeline reads ISIC pixels only on the researcher's own machine
  or in a Kaggle session where the dataset is attached under Kaggle's terms.
* All reported numbers are non-commercial research measurements on the fixed
  1,500 TRAIN / 500 validation split. The 500-image internal holdout and PH2 are
  excluded from every confirmatory claim in this repository.
* Derived figures that rendered source dermoscopic pixels were removed from
  public tracking (see `RELEASE_HYGIENE_RECORD.md`); the tracked Track A figure
  is generated from numeric tables and opens no image file.

**CC BY-NC 4.0 obligations that apply to downstream users:** attribution, a link
to the license, an indication of changes, and **no commercial use**. If this code
or its results were ever used commercially, ISIC data would have to be replaced
or separately licensed. Redistributing the images themselves is a separate act
that this repository does not perform.

---

## 2. SIIM-ISIC 2020 — external cohort (planned; Phase C, not executed)

| Field | Value |
|---|---|
| Dataset | SIIM-ISIC Melanoma Classification (33,126 images, 2,056 patients with `patient_id`) |
| DOI | 10.34970/2020-ds01 |
| License | **CC BY-NC 4.0** |
| Additional requirement | Kaggle competition rules; the `patient_id` field must be used for patient-grouped splits |

**Status in this repository:** *not downloaded, not screened, not evaluated.*
Phase C3 is owner-gated on GPU/data authorization. If executed, the pipeline must
use `scripts/prepare_external_isic2020.py`, which is required to:

1. exclude every `isic_id` present in ISIC 2019;
2. run `pHash` and `dHash` (Hamming distance ≤ 8) against all 2,500 adapted ISIC
   2019 images and drop flagged images **plus their entire `patient_id` cluster**;
3. state explicitly that perceptual hashing *screens* for likely near-duplicates
   and does **not** prove zero image or patient overlap;
4. write `deliverables/external_isic2020_manifest.json` and its SHA-256 **before**
   any inference, with the prevalence-weighted sampling scheme predeclared.

---

## 3. PH2 — historical internal development corpus

| Field | Value |
|---|---|
| Dataset | PH2 dermoscopy image database (200 images, 80 common nevi / 80 atypical nevi / 40 melanomas) |
| Source | http://www.fc.up.pt/addi/ph2%20database.html (Instituto de Engenharia Biomédica / Universidade do Porto) |
| License | Academic, non-commercial research use |
| Status here | Earlier pilot/instrument-validation corpus. **Not** a clean unused external test, and excluded from confirmatory claims (see `PROJECT_FULL_OVERVIEW_AND_GAPS.md`). |

No PH2 pixel is tracked in this repository.

---

## 4. EditGuard (CVPR 2024) — audited upstream facts

| Field | Value |
|---|---|
| Paper | Zhang et al., *EditGuard: Versatile Image Watermarking for Tamper Localization and Copyright Protection*, CVPR 2024, pp. 11964–11974 |
| Upstream | https://github.com/xuanyuzhang21/EditGuard |
| Pinned commit used by the adapter | `174778fb371640bb31b32fcb9f7bfd440c88766b` |
| **License file at that repository root** | **none present** (audited `2026-12-05`; GitHub reports `license: null`) |
| Consequence | **Absent an explicit grant, the upstream authors retain all rights.** There is no license text in the repository to reproduce, so this file records the absence rather than fabricating terms. |

**How this repository complies:** it authors a *thin adapter*
(`src/editguard_adapter.py`) that imports an operator-supplied checkout at the
pinned commit and verifies the checkpoint MD5 before use. It does **not** vendor,
copy, track or redistribute upstream code, checkpoints or weights, and it refuses
to run if the checkout is dirty or the pinned commit differs.

**Pre-run gate for any future use:** obtain explicit written permission, or a
license statement, from the upstream authors *before* publishing results computed
with `EditGuard degrade.pth`, or restrict publication to descriptive comparison
with no redistributed artifact. Until then, EditGuard rows must be labeled
*returned/external artifact, license unverified*.

---

## 5. OmniGuard (CVPR 2025) — audited upstream facts

| Field | Value |
|---|---|
| Paper | Zhang et al., *OmniGuard: Hybrid Manipulation Localization via Augmented Versatile Deep Image Watermarking*, CVPR 2025, pp. 3008–3018 |
| arXiv | 2412.01615 |
| Upstream | https://github.com/xuanyuzhang21/OmniGuard |
| **License file at repository root** | **none present** (audited `2026-12-05`; GitHub reports `license: null`) |
| Consequence | Same as EditGuard: no license text exists to reproduce; upstream authors retain all rights; nothing may be redistributed without an explicit grant. |

**Status here:** no OmniGuard code, checkpoint or weight is tracked. The planned
Phase C2 threshold sweep **must not run** until the compatibility/licence gate in
`../docs/PHASE_C_AUTHORIZATION_GATE.md` is signed off.

---

## 6. Other third-party dependencies

| Dependency | License |
|---|---|
| NumPy | BSD-3-Clause |
| SciPy | BSD-3-Clause |
| OpenCV (`opencv-python-headless`) | Apache-2.0 (OpenCV 4.x) |
| Pillow | MIT-CMU (HPND) |
| `cryptography` | Apache-2.0 OR BSD-3-Clause |
| PyWavelets | MIT |
| PyTorch / torchvision (test + training extras only) | BSD-3-Clause |
| Numba (optional acceleration extra) | BSD-2-Clause |
| pytest | MIT |
| matplotlib (presentation extra) | PSF-based matplotlib license |
| python-pptx (presentation extra) | MIT |

None of these are vendored; they are installed from their package indexes under
their own terms.

---

## 7. What this repository does **not** contain

* No raw or resized dermoscopic photograph (`.jpg`/`.png`/`.tif`/`.bmp`/`.dcm`).
* No model checkpoint or weight file (`.pth`/`.pt`/`.onnx`/`.safetensors`).
* No private key (`.pem`/`.key`), credential, or `.env` file.
* No tracked archive (`.zip`) — archives are distributed via GitHub Releases.
* No vendored third-party source tree.

`python scripts/check_release_hygiene.py` enforces these statements against the
tracked tree and exits non-zero if any is violated. Extension and palette
screening are heuristics: they do not prove that a derived figure contains no
medical structure, and they say nothing about provenance.

---

## 8. Neural baseline licensing: WAM replaces EditGuard/OmniGuard

Audited with the GitHub API on 2026-12-05:

| Repository | `license` | Consequence |
|---|---|---|
| `xuanyuzhang21/EditGuard` | `null` (no licence file) | No permission to publish numbers computed from its checkpoints |
| `xuanyuzhang21/OmniGuard` | `null` (no licence file) | Same |
| `facebookresearch/watermark-anything` (Meta FAIR WAM, ICLR 2025) | **MIT** | Usable as a published comparator, with attribution |

The project therefore treats EditGuard and OmniGuard as *prior art to cite*, not as
baselines to run, and intends the MIT-licensed WAM checkpoint as its neural
comparator. If that run happens:

* `wam_mit.pth` is **never** committed. Only its SHA-256, its download URL, the
  upstream commit and the licence text reference are recorded here.
* No per-image figure derived from the checkpoint is committed; the paper reports
  aggregate metrics (PSNR/SSIM recomputed from source vs. watermarked pixels,
  intact-image false-positive rate, pixel PR-AUC, fixed-FPR operating points,
  message bit accuracy).
* WAM is presented as a *separate contract* — embedded, zero sidecar bytes, nonzero
  pixel distortion, statistical detection — and never pooled into one ranking with
  detached cryptographic evidence.
* If the checkpoint cannot be obtained under MIT on the machine that runs it, the
  comparison is omitted rather than approximated.

This paragraph records an audit, not a grant. MIT is permissive, but it is still a
condition: attribution must travel with any published numbers.
